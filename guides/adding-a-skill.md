---
type: guide
status: current
date: "2026-08-19"
title: "Adding a Skill"
topics: ["omniclaude", "skills", "how-to"]
refs: []
---

# Adding a Skill

## Overview

A skill is a named procedure that Claude Code can run as a slash command. The
skills of the full OmniNode plugin live in the omniclaude repository under
`plugins/onex/skills/`, one directory per skill. The directory name is the
skill name, in snake_case (`hostile_reviewer`, `merge_sweep`), and Claude Code
invokes it with the plugin's namespace: `/onex:hostile_reviewer`.

This guide is for contributors to that full plugin. The public plugin a user
installs from the `omninode-tools` marketplace is built from
`plugins/onex-delegate` and ships one skill, `/onex:delegate`; the repository
publishes the skills you add here only through the developer marketplace (see
[Deploy](#deploy)).

Every skill declares one of two kinds in its front matter:

| `skill_kind` | What the skill is | What its directory may hold |
|---|---|---|
| `dispatch` | One `onex skill <name>` command that runs a backing node and prints one typed result | Markdown, plus `topics.yaml`; no Python or shell files and no `_lib/` directory |
| `methodology` | A written procedure that Claude follows step by step | `SKILL.md`, and supporting files such as `prompt.md` |

A missing or invalid `skill_kind` fails the repository's `skill-receipt-mode-gate`
check, unless the skill is on that check's allowlist of older skills.
[Authoring an ONEX Skill](authoring-an-onex-skill.md) lists the rules the check
enforces.

**Before creating a skill**, decide where the logic belongs. A skill in omniclaude
is the invocation surface; multi-step workflows, state kept across steps, retries
and long-running background processes belong in a node in omnimarket, which a
dispatch skill then calls. See
[Skill Lifecycle](../architecture/omniclaude-skill-lifecycle.md) for the full
decision rule and examples.

---

## Path 1: a dispatch skill backed by a node

Use this path when the work is done by a node. The skill itself carries no logic.

1. **The node exists.** The backing node lives in omnimarket
   (`src/omnimarket/nodes/<node_name>/`) and is registered as an `onex.nodes`
   entry point.

2. **Map the skill to the node.** Add an entry to
   `src/omnibase_infra/cli/skill_mapping.yaml` in omnibase_infra. The `onex skill`
   command reads this file; its header says adding a skill "is a YAML edit + a
   fixture, never a CLI code change". The entry for `hostile_reviewer`:

   ```yaml
   - skill_name: hostile_reviewer
     node_name: node_hostile_reviewer_orchestrator
     args:
       - {name: pr-number, payload_field: pr_number, arg_type: integer}
       - {name: repo, payload_field: repo, arg_type: string}
       - {name: file-path, payload_field: file_path, arg_type: string}
       - {name: models, payload_field: models, arg_type: string_list}
       - {name: dry-run, payload_field: dry_run, arg_type: boolean, default: false}
   ```

   Each arg becomes a field of the node's input payload. `arg_type` is one of
   `string`, `integer`, `boolean` (a presence flag such as `--dry-run`),
   `string_list` (split on commas) or `json` (the value is parsed as a JSON
   document).

3. **Write the skill directory** in omniclaude:

   ```
   plugins/onex/skills/my_skill/
   ├── SKILL.md      # front matter and a short description
   └── prompt.md     # the one command and how to present its result
   ```

   `SKILL.md` starts with front matter that sets `skill_kind: dispatch`:

   ```markdown
   ---
   description: One sentence on what the skill does and when to use it.
   version: 1.0.0
   category: review
   args:
     - name: --repo
       description: string arg
       required: false
   skill_kind: dispatch
   ---

   # /onex:my_skill — one command, one typed result
   ```

   `prompt.md` gives the single command, for example
   `uv run onex skill my_skill [--repo <v>]`, and says how to present the JSON it
   prints (`status`, `result`, `artifact_refs`). Copy the shape of
   `plugins/onex/skills/hostile_reviewer/`, which holds `SKILL.md`, `prompt.md`
   and a `topics.yaml` whose header calls it the source of truth for the skill's
   Kafka topics.

A dispatch skill directory may not contain `.py`, `.sh`, `.bash` or `.zsh` files or
a `_lib/` directory, and its markdown may not call `onex run`, `onex node` or
`onex run-node` directly.

---

## Path 2: a methodology skill

Use this path for a procedure Claude follows itself, with no backing node (for
example `retro`, `handoff` or the `lean_*` skills).

```
plugins/onex/skills/my_skill/
├── SKILL.md      # required
└── prompt.md     # optional: the longer step-by-step procedure
```

`SKILL.md` front matter sets `skill_kind: methodology`:

```markdown
---
description: One sentence on what the skill does and when to use it.
version: 1.0.0
category: process
skill_kind: methodology
---

# My Skill

What the skill does, when to use it, and the steps Claude follows.
```

The receipt-mode check sets no heading requirements for a methodology skill. Write
the body so Claude can follow it during execution: short sections, numbered steps,
and explicit exit criteria.

---

## Deploy

Skills live in the full plugin `plugins/onex`, which the repository publishes only
through the developer marketplace `omninode-tools-dev`. From the root of an
omniclaude checkout:

```bash
claude plugin marketplace add plugins/onex-dev-marketplace   # first time only
claude plugin marketplace update omninode-tools-dev
claude plugin uninstall onex@omninode-tools-dev && claude plugin install onex@omninode-tools-dev
```

The first time, run only the `install` command.

Start a new Claude Code session and invoke the skill:

```
/onex:my_skill
```

If the skill does not appear:

1. Check that `plugins/onex/skills/my_skill/SKILL.md` exists and starts with a
   `---` front matter block.
2. Start a new session so Claude Code reloads the plugin.
3. Check the tree Claude Code actually loads, not the plugin cache:

   ```bash
   READBACK=plugins/onex/hooks/lib/plugin_deploy_readback.py
   python3 "$READBACK"                                  # full readback
   LOAD_PATH=$(python3 "$READBACK" --json --no-fetch | jq -r '.resolved_load_path // empty')
   [ -n "$LOAD_PATH" ] || { echo "load path unresolved — fix that first"; exit 1; }
   ls "$LOAD_PATH/skills/"
   ```

---

## Reference

- Skill directories: `plugins/onex/skills/*/SKILL.md` (omniclaude)
- Skill-to-node mapping: `src/omnibase_infra/cli/skill_mapping.yaml` (omnibase_infra)
- The `onex skill` command: `src/omnibase_infra/cli/cli_skill.py` (omnibase_infra)
- [Authoring an ONEX Skill](authoring-an-onex-skill.md) — the rules the CI gate enforces
- [Skill Lifecycle](../architecture/omniclaude-skill-lifecycle.md) — when to put logic in omnimarket instead
