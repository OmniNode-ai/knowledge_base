---
type: runbook
status: current
date: "2026-07-27"
title: "Node-skill package co-install (omnimarket) "
topics: [omnibase-infra, node, skill, package, install]
refs: []
---

<!--
SPDX-FileCopyrightText: 2025 OmniNode.ai Inc.
SPDX-License-Identifier: MIT
-->

# Node-skill package co-install (omnimarket)

This runbook is for maintainers who run a registry of clones. A user who installed the `omninode-onex` package has no `$OMNI_HOME` and does not run it.

## Symptom

Node-backed skill CLIs run from the omnibase_infra venv fail:

```console
$ onex run-node node_pr_lifecycle_orchestrator
Unknown node 'node_pr_lifecycle_orchestrator'. Known nodes: node_aislop_sweep, ...
```

## Root cause (verified)

The omnibase_infra venv held a **manually `uv pip install`-ed omnimarket `0.1.0`
snapshot** (git `main` @ `5f88d0d`, 2026-04-12 — see the package's
`direct_url.json`). omnimarket is **not** declared in `pyproject.toml` / `uv.lock`,
so `uv sync` never installs or refreshes it; the April snapshot simply went stale.
It predates `node_pr_lifecycle_orchestrator` and the current node set (25 nodes in
the snapshot vs well over a thousand today), so the `onex.nodes` entry-point lookup returns
`Unknown node`.

## Why omnimarket is co-installed, not a `pyproject` dependency (the canonical design)

This is **not** a limitation to fix upstream — it is the repo layering boundary.
Repo layering is `compat -> core -> spi -> infra`, and **omnimarket sits ABOVE
infra** (omnimarket depends on `omnibase-infra`, a `>=0.38.x,<0.39.0` range). Declaring
omnimarket as an omnibase_infra dependency would **invert the layer graph** and
publish a dependency cycle in the omnibase-infra wheel. The direction is fixed by
the architecture: **omnibase_infra must not depend on omnimarket.**

Instead, the `onex` CLI shipped in omnibase_infra composes market nodes at
**runtime** via co-installed `onex.nodes` entry-points. omnimarket is a *provider*
discovered at runtime, never a build/lock dependency. `scripts/install-node-skill-package.sh`
is the **canonical co-install** step that places that provider into an operator's
venv. It installs `--no-deps` because the infra venv already supplies every
lower-layer omni dependency; `--no-deps` layers the provider on top without
re-resolving (or downgrading) the layer beneath it.

This is the same design rule the header of `scripts/reconcile-workspace-venvs.sh`
states: omnimarket is deliberately absent from omnibase_infra's `pyproject.toml` and
`uv.lock`, and is composed at runtime through `onex.nodes` entry points.

## The co-install (operator-run — mutates the venv)

`scripts/install-node-skill-package.sh` encapsulates the vetted install. It is
gated behind `--execute`; without it, it prints the plan only. It never runs on
import or in CI — nothing invokes it automatically.

```bash
# the workspace root that holds an omnimarket clone (required: the co-installed
# pin versions are read from the ref's pyproject.toml through that clone)
export OMNI_HOME=<workspace root containing an omnimarket clone>
# from the omnibase_infra repo root, with the target venv active
scripts/install-node-skill-package.sh                    # dry-run plan
scripts/install-node-skill-package.sh --execute          # apply to $VIRTUAL_ENV
scripts/install-node-skill-package.sh --execute /path/to/venv/bin/python
# bump the rev without editing the script:
OMNIMARKET_REF=<newer-sha> scripts/install-node-skill-package.sh --execute
```

The ref is **resolved dynamically** from omnimarket's live `dev` HEAD
via `git ls-remote`, falling back to the local canonical clone at
`$OMNI_HOME/omnimarket` when offline. A hand-edited SHA literal here goes stale
the moment `omnimarket@dev` advances past it — that staleness was the
recurrence mechanism (see "Recurrence and the drift guard" below). Set
`OMNIMARKET_REF=<sha>` to pin an exact rev for reproducibility or offline use;
that override always wins outright.

Exit codes: `0` plan printed, or install applied, verified and read back; `1` a
precondition failed (for example no omnimarket clone under `$OMNI_HOME`), or
verification or the readback failed after the install; `3` refused because a step
would downgrade or remove an installed package; `4` busy because another lane holds
the venv lock. The last step reads the venv back against the ref, so success is a
readback, not an exit status.

## Before / after (proven in a clean throwaway venv, canonical `.venv` untouched)

```console
# BEFORE — fresh infra venv (uv pip install -e .), no omnimarket
$ onex skill merge_sweep --inventory-only
Unknown node 'node_pr_lifecycle_orchestrator'. ...

# AFTER — scripts/install-node-skill-package.sh --execute <throwaway-venv-python>
== step 3: verify node resolution ==
OK: N onex.nodes entry points; required nodes resolved:
['node_aislop_sweep', 'node_pr_lifecycle_orchestrator', 'node_session_orchestrator']

$ onex skill merge_sweep --inventory-only   # resolves (no 'Unknown node')
$ onex skill session --help                 # resolves (no 'Unknown node')
```

## Recurrence and the drift guard

The co-install above fixed the venv once (2026-07-02) and then
silently drifted back to a stale, non-git install within days
(2026-07-06): something re-installed `omnimarket` from PyPI instead of the
canonical git-source co-install. Two compounding facts make this recur unless
guarded against:

1. **PyPI is not a fallback path.** omnimarket's last published PyPI release
   predates fixes that already merged to `dev` by weeks, and the newest
   published release is outright uninstallable (it pins a sibling package
   version that was never published). There is no PyPI version of
   omnimarket that is ever "correct" here; only the git-source co-install is.
2. **Nothing re-asserted the venv's install state.** The install script is
   operator-run once; nothing re-checked that the venv still matched the
   git-pinned install afterward.

Fact (1) is a separate release-pipeline concern. This runbook covers
the venv-side guard for fact (2), split detect/repair per CLAUDE.md's
"enforcement, not detection" rule:

- **Pre-flight (hot path, every dispatch):**
  `src/omnibase_infra/cli/omnimarket_drift_guard.py` — cheap and LOCAL ONLY
  (compares the current interpreter's installed omnimarket commit against the
  already-checked-out omnimarket clone under the workspace root; no network).
  With no canonical clone (fresh machine, CI, a customer install) it runs an
  off-registry comparison against the pins packaged in the installed wheels,
  prints exactly one `drift_guard: mode=off-registry ... verdict=IN_SYNC|DRIFTED|SKIPPED`
  line to stderr, and never refuses, so it is never silent and never blocks
  environments where the workspace-root convention doesn't apply. On a real
  mismatch against a clone it first runs the workspace reconciler once (the CLI
  passes it in; the guard module itself owns no install logic), re-checks, and
  continues if the re-check is clean; if drift remains it raises a
  `click.ClickException` naming both commits and pointing at the repair
  command below.

  Wired on **all three** dispatch surfaces that can reach an omnimarket-provided
  node: `onex skill`, `onex node` / `onex run`, and
  `onex delegate` (`node_delegate_skill_orchestrator` is
  omnimarket-provided, and this surface previously had no guard at all, so a
  drifted venv surfaced as a bare contract-resolution failure). Each surface
  binds `--omnibase-path` to the `$OMNIBASE_PATH` envvar; that binding is load-bearing,
  since nothing passes the flag explicitly and an unbound guard silently
  receives `omni_home=None` and never fires.
- **Repair (session/cron tick, or run by hand):**
  `scripts/check-omnimarket-venv-drift.sh [--repair|--dry-run] [PYTHON]` — takes
  the venv lock, fast-forwards the canonical clone to the resolved `origin/dev`
  SHA (network), compares against the target venv, and with `--repair` re-runs
  `install-node-skill-package.sh` pinned to that SHA, then reads the venv back
  against it. `--dry-run` prints the plan and changes nothing (it cannot be
  combined with `--repair`). Exit 0 = no drift (or repaired); exit 1 = drift
  found and not repaired; exit 3 = refused because a step would downgrade or
  remove an installed package; exit 4 = busy, another lane holds the venv lock.

```bash
# detect only (safe, no mutation)
scripts/check-omnimarket-venv-drift.sh /path/to/venv/bin/python

# detect + repair
scripts/check-omnimarket-venv-drift.sh --repair /path/to/venv/bin/python
```

Wire the repair invocation to a session/cron tick so drift self-heals instead
of waiting on the next operator to hit the pre-flight error. The automated repair
the guard itself invokes is `scripts/reconcile-workspace-venvs.sh`, which installs
the composed provider first and then runs `uv sync --inexact` against the lock, so
the lock sync does not uninstall omnimarket.

`--repair` re-runs `install-node-skill-package.sh`, whose step 3 is the
post-sync smoke: it asserts the mapped operator-skill nodes
(`node_pr_lifecycle_orchestrator`, `node_session_orchestrator`, plus
`node_aislop_sweep` as a broad canary) actually resolve from the `onex.nodes`
entry points afterward. A repair that installs but leaves nodes unresolvable
exits non-zero rather than reporting success.

### Overriding the refusal (`ONEX_ALLOW_OMNIMARKET_DRIFT`)

Refusal is default-ON and fail-closed. The one supported way past it is:

```bash
ONEX_ALLOW_OMNIMARKET_DRIFT=1 onex skill <name> ...
```

The flag form `--allow-omnimarket-drift` does the same on `onex skill`, `onex node`
and `onex delegate`.

The variable is named in every refusal message, so the escape hatch is
discoverable from the failure itself. Semantics:

- Only explicit affirmatives (`1`, `true`, `yes`, `on`, case-insensitive)
  override. Empty, `0`, `false`, and anything unrecognized still refuse —
  ambiguity fails closed, and a variable left exported from a previous session
  must not silently disable the guard.
- An override that actually suppresses a refusal logs a WARNING on every
  dispatch. A silent bypass would recreate the invisible-drift failure the
  guard exists to end.
- Output produced under an override comes from an unverified omnimarket build
  and is **not** evidence. Repair, don't override, for anything that will be
  cited.

Do not "work around" the guard by unsetting `$OMNIBASE_PATH`: with it unset the
guard takes the off-registry path, which reports on stderr but never refuses, on
every surface.
