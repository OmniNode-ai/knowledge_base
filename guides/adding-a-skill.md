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

This guide is for contributors to that full plugin.

Every skill declares one of two kinds in its front matter:

| `skill_kind` | What the skill is |
|---|---|
| `dispatch` | One `onex skill <name>` command that runs a backing node and prints one typed result |
| `methodology` | A written procedure that Claude follows step by step |

**Before creating a skill**, decide where the logic belongs. See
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

   Each arg becomes a field of the node's input payload.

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

Write the body so Claude can follow it during execution: short sections, numbered
steps, and explicit exit criteria.

---

## Deploy

From the root of an omniclaude checkout:

```bash
claude plugin marketplace add plugins/onex-dev-marketplace   # first time only
claude plugin marketplace update omninode-tools-dev
claude plugin uninstall onex@omninode-tools-dev && claude plugin install onex@omninode-tools-dev
```

Start a new Claude Code session and invoke the skill:

```
/onex:my_skill
```

If the skill does not appear:

1. Check that `plugins/onex/skills/my_skill/SKILL.md` exists and starts with a
   `---` front matter block.
2. Start a new session so Claude Code reloads the plugin.

---

## Reference

- Skill directories: `plugins/onex/skills/*/SKILL.md` (omniclaude)
- Skill-to-node mapping: `src/omnibase_infra/cli/skill_mapping.yaml` (omnibase_infra)
- The `onex skill` command: `src/omnibase_infra/cli/cli_skill.py` (omnibase_infra)
- [Authoring an ONEX Skill](authoring-an-onex-skill.md) — the rules the CI gate enforces
- [Skill Lifecycle](../architecture/omniclaude-skill-lifecycle.md) — when to put logic in omnimarket instead
