---
type: reference
status: current
date: "2026-02-24"
title: "Cross-Repo Merge Dependency Graph"
topics: [ci, merge-ordering, cross-repo, release-coordination]
refs: [adrs/ADR-0034-core-infra-dependency-boundary.md]
---

# Cross-Repo Merge Dependency Graph

OmniNode's Python packages live in separate repositories that depend on each other. When one
change spans several repositories, the order in which its pull requests merge follows those
dependencies. This page gives the declared order and the merge rules that follow from it.

## The declared order

The order is a data file in `omnibase_core`, `src/omnibase_core/contracts/repo_layers.yaml`,
which gives each repository a layer number. A repository may depend only on repositories at
a strictly lower layer, and two repositories on the same layer may not depend on each other.
Among the repositories it lists are these Python packages:

| Layer | Repository | Python distribution |
|---|---|---|
| 1 | `omnibase_core` | `omnibase-core` |
| 2 | `omnibase_spi` | `omnibase-spi` |
| 2 | `onex_change_control` | `onex-change-control` |
| 3 | `omnibase_infra` | `omnibase-infra` |
| 4 | `omnimemory` | `omninode-memory` |
| 5 | `omnimarket` | `omnimarket` |
| 6 | `omniintelligence` | `omninode-intelligence` |
| 7 | `omniclaude` | `omninode-claude` |

The `[project]` dependencies each repository declares on its default branch follow that
order:

- `omnibase_core` depends on none of the others.
- `omnibase_spi` depends on `omnibase-core`.
- `omnibase_infra` depends on `omnibase-core` and `omnibase-spi`.
- `omnimemory` (`omninode-memory`) depends on `omnibase-core`, `omnibase-spi` and `omnibase-infra`.
- `omnimarket` depends on `omnibase-core`, `omnibase-spi`, `omnibase-infra` and `omninode-memory`.
- `omniintelligence` depends on `omnibase-core`, `omnibase-infra` and `omnimarket`.

The same staircase for the three platform packages is explained in
[the repository map](../architecture/repository-map-and-runtime-concepts.md), and the
boundary between core and infra in
[ADR-0034](../adrs/ADR-0034-core-infra-dependency-boundary.md).

## How the order is checked in omnibase_core

In `omnibase_core` a dependency-direction check runs as the `check-dependency-direction`
pre-commit hook and as a step of the repository's CI. It reads `repo_layers.yaml` and
nothing else to decide direction, and it looks at every channel through which one
repository can reach another, from Python imports and `pyproject.toml` dependencies to
Dockerfile installs and workflow checkouts. A new dependency on a same-layer or
higher-layer repository fails the check.

## Merge rules that follow from the order

1. **Merge from the lowest layer up.** A change that touches `omnibase_core` and
   `omnibase_infra` merges in core first. A change that touches `omnibase_spi` and
   `omnibase_core` also merges in core first: spi imports core, not the other way round.
2. **Say so in the pull request.** When a pull request needs an upstream release, name the
   upstream change and the release in its description so a reviewer can check the order.

For an example of a downstream repository moving its version floors, the `pyproject.toml`
comments in `omnimarket` record each floor raise with the release that made it necessary.

## Common cases

**A new protocol with an implementation:**

```
1. omnibase_core   — any model types the protocol's signatures need
2. omnibase_spi    — the protocol, depending on the released core
3. omnibase_infra  — the implementation, with raised core and spi floors
```

**A capability in omnimarket that a coding-agent hook uses:**

```
1. omnimarket  — the node, then a release
2. omniclaude  — the hook, with the omnimarket floor raised to that release
```

## Current limits

- In `omnibase_core`'s `repo_layers.yaml`, `onex_change_control` is marked as being retired.
- In `omnibase_core`, dependency-direction violations that already existed are recorded in
  a baseline file, `.onex_ratchets/dependency_direction_baseline.yaml`, that may only shrink.

## Related Documentation

- [ADR-0034](../adrs/ADR-0034-core-infra-dependency-boundary.md) — Core-Infra Dependency Boundary
- [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md)
- [Repository registry](repository-registry.md)
