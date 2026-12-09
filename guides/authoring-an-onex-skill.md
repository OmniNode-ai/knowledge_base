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
omnibase_core. Its command line:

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

Skills written before the gate existed and not yet converted are listed in
`.onex_ratchets/skill_receipt_mode_allowlist.yaml` in omniclaude, and their
findings are tolerated.

## Dispatch skill shape

A compliant dispatch skill looks like `plugins/onex/skills/hostile_reviewer/`:

- `SKILL.md`: front matter with `description`, `version`, `category`, `tags`,
  `args` (each with `name`, `description`, `required`) and `skill_kind: dispatch`,
  then a short statement of what the skill does and does not do.
- `prompt.md`: the single command and how to present its result.
- `topics.yaml`: the skill's Kafka topics.

When `onex skill` runs, runtime logs go to a capture file, not to Claude's context.

`onex skill <name>` finds the node through `src/omnibase_infra/cli/skill_mapping.yaml`
in omnibase_infra. A dispatch skill without an entry there returns "Unknown skill".
[Adding a Skill](adding-a-skill.md) shows an entry.

## Methodology skills

A methodology skill is a procedure Claude follows. When it references a file in its
own directory, use the plugin root variable:
`${CLAUDE_PLUGIN_ROOT}/skills/<skill_name>/<file>`.

Good practice for any skill:

1. Say when the skill is done and what success looks like.
2. Pass structured data (JSON) between phases rather than prose.
3. Keep `SKILL.md` scannable: headings, numbered steps, code blocks.
4. Never embed a secret; read credentials from the environment.

## Output suppression

The output suppression contract, written at the top of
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

That test does not scan a new skill automatically, so follow the contract by hand.
Dispatch skills meet it by construction.
