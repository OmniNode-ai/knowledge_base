---
type: guide
status: current
date: "2026-09-01"
title: "Authoring an ONEX Skill"
topics: ["omniclaude", "skills", "reference"]
refs: ["guides/adding-a-skill.md"]
---

# Authoring an ONEX Skill

This page is the reference behind [Adding a Skill](adding-a-skill.md), which walks
through creating, mapping and deploying a skill. Here are the rules a skill in
omniclaude's `plugins/onex/skills/` must meet, the check that enforces them, and
the conventions for skills whose prompts run shell commands.

## The receipt-mode gate

The rule behind the gate is that **a dispatch skill is one CLI call**. Building
the payload, running the node and extracting the result all happen inside the
`onex skill` command (or `onex delegate`), so the skill's markdown only names the
command and says how to present what it prints.

The validator is `omnibase_core.validators.skill_dispatch_receipt_mode` in
omnibase_core. omniclaude runs it in the `skill-receipt-mode-gate` CI job over the
whole skills tree:

```bash
python -m omnibase_core.validators.skill_dispatch_receipt_mode \
    --skills-root plugins/onex/skills \
    --allowlist .onex_ratchets/skill_receipt_mode_allowlist.yaml
```

`scripts/check_skill_dispatch_receipt_mode_wrapper.sh` runs the same command
against a pinned omnibase_core. Directories whose names start with `_` (`_lib`,
`_bin`, `_shared`) are shared infrastructure, not skills, and are skipped.

It applies four checks to every skill:

| Check | Applies to | Fails when |
|---|---|---|
| (a) `skill_kind` | every skill | front matter has no `skill_kind`, or a value other than `dispatch` or `methodology` |
| (b) bare dispatch | `dispatch` | the markdown contains `onex run`, `onex node` or `onex run-node` (with or without `uv run` in front); the accepted forms are `onex skill` and `onex delegate` |
| (c) executable logic | `dispatch` | the directory contains a `.py`, `.sh`, `.bash` or `.zsh` file, or a `_lib/` directory |
| (d) prompt consistency | `dispatch` | the markdown tells Claude to `cat` a `workflow_result.json` or to "surface the JSON verbatim"; a line that forbids it is allowed |

`skill_kind` may sit at the top level of the front matter or under `metadata` (as `onex.skill_kind` or `skill_kind`).

### The ratchet allowlist

Skills written before the gate existed and not yet converted are listed in
`.onex_ratchets/skill_receipt_mode_allowlist.yaml` in omniclaude, and their
findings are tolerated. The list only shrinks. The gate fails if:

- a skill that is not listed has findings (so every new skill must pass);
- a listed skill now passes (a stale entry that must be removed);
- a listed skill no longer exists.

A new skill can never be added to the allowlist. A skill that does not run a node
declares `skill_kind: methodology` instead.

## Dispatch skill shape

A compliant dispatch skill looks like `plugins/onex/skills/hostile_reviewer/`:

- `SKILL.md`: front matter with `description`, `version`, `category`, `tags`,
  `args` (each with `name`, `description`, `required`) and `skill_kind: dispatch`,
  then a short statement of what the skill does and does not do.
- `prompt.md`: the single command and how to present its result.
- `topics.yaml`: the skill's Kafka topics.

The whole of the command section of `hostile_reviewer/prompt.md`:

```bash
uv run onex skill hostile_reviewer [--pr-number <n>] [--repo <v>] [--file-path <v>] [--models <a,b>] [--dry-run]
```

The command prints exactly one JSON object, a `ModelSkillResult`, to stdout:
`status` (`completed`, `failed` or `timeout`), `result` (the backing node's full
result) and `artifact_refs` (handles to the captured runtime log and full result).
Runtime logs go to a capture file, not to Claude's context. On a non-zero exit the
error is inside `result`; the prompt tells Claude to report it rather than fall
back to doing the work inline.

### The backing mapping

`onex skill <name>` finds the node through `src/omnibase_infra/cli/skill_mapping.yaml`
in omnibase_infra. A dispatch skill without an entry there returns "Unknown skill".
Each entry has these fields:

| Field | Meaning |
|---|---|
| `skill_name` | name as invoked: `onex skill <skill_name>` |
| `node_name` | the backing node, an entry in the `onex.nodes` entry-point group |
| `result_model` | optional; a core or infra result model (a market-owned result is never named here) |
| `event_bus` | backend override (default `inmemory`) |
| `publish_terminal_to_lane` | optional lane on which to publish the result to the contract's terminal event |
| `timeout` | dispatch timeout in seconds (default 300) |
| `args` | CLI argument to payload field specs: `name`, `payload_field`, `arg_type`, optional `default` |
| `static_payload` | payload fields set regardless of arguments |
| `classifiers` | keyword classification for unset fields (used by `delegate`) |

`arg_type` is `string`, `integer`, `boolean` (a presence flag) or `string_list`
(comma-separated). Only fields the node's request model accepts can be arguments.

## Methodology skills

A methodology skill is a procedure Claude follows. It may hold `prompt.md` and
other supporting files, and the gate checks only its `skill_kind`. When it does
reference a file in its own directory, use the plugin root variable:
`${CLAUDE_PLUGIN_ROOT}/skills/<skill_name>/<file>`.

A skill that coordinates other agents should state its own dispatch rules in its
`SKILL.md`; there is no shared rule set. For an example, see the "Dispatch
Contracts" section of `plugins/onex/skills/multi_agent/SKILL.md`, which forbids
the orchestrator from editing files itself and keeps git operations out of the
agents it spawns.

Good practice for any skill:

1. Say when the skill is done and what success looks like.
2. Pass structured data (JSON) between phases rather than prose.
3. Keep `SKILL.md` scannable: headings, numbered steps, code blocks.
4. Never embed a secret; read credentials from the environment.

## Output suppression

Every line a skill's shell command prints enters Claude's context. The output
suppression contract, written at the top of
`tests/unit/skills/test_output_suppression.py` in omniclaude, is:

- `grep` calls in bash blocks are followed by `| head`, `| wc`, or use `-l`/`-c`;
- `gh pr list` uses `--limit` of at most 50, or pipes to `head`;
- `pull-all.sh` invocations pipe to `| tail -N` or to `2>/dev/null`;
- `docker logs` calls include `--tail N`;
- `pytest` calls do not use `-v` (use `-q --tb=short`).

In practice that means one of three patterns: discard output Claude does not need
(`> /dev/null 2>&1`, `--quiet`), trim output it needs part of (`| tail -50`,
`| head -20`, `--tail 20`), or have the command print one compact JSON result on
stdout, as `onex skill` does.

That test file checks the `prompt.md` of three named skills (`aislop_sweep`,
`merge_sweep`, `local_review`). A new skill is not scanned automatically, so follow
the contract by hand. Dispatch skills meet it by construction.
