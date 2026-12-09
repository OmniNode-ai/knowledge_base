---
type: architecture
status: accepted
date: "2026-06-24"
title: "Skill Lifecycle: When a Skill Stays in omniclaude vs. Moves to omnimarket"
topics: ["omniclaude", "skills", "omnimarket"]
refs: []
---

# Skill Lifecycle: When a Skill Stays in omniclaude vs. Moves to omnimarket

**Status**: Current
**Last verified**: 2026-12-09

---

> **Scope:** this page describes the broader omniclaude repository and its development
> conventions. The installed customer plugin contains only `/onex:delegate`; see the
> [repository charter](omniclaude-repo-charter.md#installed-plugin-versus-repository-scope).
> The skills described here live under `plugins/onex/skills/` in omniclaude.

## The One Rule

> A skill file (`SKILL.md`) is a **thin UX trigger**. It publishes a command
> event and formats a result. It contains no multi-step orchestration logic.

If your skill has more than one `## Step` section that describes execution
logic, it is an orchestrator that belongs in omnimarket, not a skill stub in
omniclaude.

---

## Boundary Table

| Belongs in omniclaude | Belongs in omnimarket |
|----------------------|----------------------|
| `/skill-name` invocation surface | Multi-step workflow FSM |
| Prompt formatting and UX text | State persistence across steps |
| Routing the invocation to the correct Market node | Retry logic and circuit breakers |
| Static configuration (which node to call) | Error classification and recovery |
| Agent YAML definitions | Business rule evaluation |
| Hook scripts (session lifecycle) | Long-running background processes |
| Context injection (pattern enrichment) | Kafka consumer loops |
| Event emission (fire-and-forget to daemon) | Cross-repo coordination logic |

---

## Decision Flowchart

```
New automation needed
        |
Does it need to run outside Claude Code?
  (headless, cron, Cursor, Codex, other IDE)
        |
       YES ──────────────────────────────────► omnimarket node
        |
       NO
        |
Does it run for more than a few seconds synchronously?
        |
       YES ──────────────────────────────────► omnimarket node
        |
       NO
        |
Does it store state between invocations?
        |
       YES ──────────────────────────────────► omnimarket node
        |
       NO
        |
Does it have more than one execution step?
        |
       YES ──────────────────────────────────► omnimarket node + thin skill stub here
        |
       NO
        |
       ──────────────────────────────────────► skill stub in omniclaude only
```

---

## Concrete Examples

### Stays in omniclaude only

**`/login`** — binds the terminal to a named agent. One action, no state, no
external execution.

**`/recall`** — queries the memory index, formats results. Pure lookup, no
orchestration.

**`/set_session`** — writes a session marker file. Single side effect, no
multi-step logic.

### Thin stub in omniclaude, execution in omnimarket

**`/merge_sweep`** — the skill stub dispatches to `node_pr_lifecycle_orchestrator`
in omnimarket. The multi-step poll-triage-merge logic lives in the node.

**`/dod_sweep`** — the skill stub dispatches to `node_dod_sweep_orchestrator`.
The verification contract and evidence checks run in the node.

**`/ticket_pipeline`** — not yet a thin stub. The `node_ticket_pipeline` node exists
in omnimarket, but the omniclaude skill still carries multi-step execution text
(phase table, steps, closeout procedure) and has no entry in `skill_mapping.yaml`.
It is an orchestrating skill awaiting migration to the node.

### Not a skill at all

**Emit daemon** — started by `session-start.sh`, not a skill. Runs persistently.
Implementation lives entirely in omnimarket `node_emit_daemon`.

**Intelligence processing** — runs in omniintelligence. omniclaude emits the
event; omniintelligence processes it. No skill involved.

---

## What "Thin Stub" Looks Like

A correct dispatch skill in omniclaude is markdown only and consists of one CLI
call. Its `SKILL.md` declares `skill_kind: dispatch` in the frontmatter, and the
body names a single command, for example:

```markdown
**Command**: `uv run onex skill merge_sweep` (run from the omnibase_infra checkout)
**Backing node**: `node_pr_lifecycle_orchestrator` (omnimarket)

A dispatch skill IS one CLI call. There is no procedure to learn here.
```

The `onex skill` entrypoint in omnibase_infra resolves the skill-to-node mapping
from the declarative `skill_mapping.yaml` registry, dispatches the backing node,
and prints one typed `ModelSkillResult`. A `prompt.md` beside the `SKILL.md`
covers result presentation, and an optional `topics.yaml` declares topics.

The stub does not describe the merge algorithm, retry policy, or triage logic.
Those descriptions belong in omnimarket's node documentation.

---

## Migration: Moving a Skill to omnimarket

When a skill that currently contains logic needs to move:

1. Create the omnimarket node in a separate worktree of omnimarket
2. Move the execution logic into the node handler
3. Add a contract YAML to the node declaring its topics
4. Replace the skill body in omniclaude with a thin dispatch skill
5. Register the skill in `skill_mapping.yaml` in omnibase_infra
6. Link the two pull requests to each other

---

## Migration Status

The extraction is ongoing. Current state:

- 153 node directories in `src/omniclaude/nodes/` (114 of them `node_skill_*_orchestrator` shims, counted 2026-12-09) are queued for migration to omnimarket
- Skill shims (`node_skill_*`) are allowed as temporary wrappers — no custom handler code
- The emit daemon extraction is complete
- `TopicBase` enum extraction is complete

Do not add new handler logic to existing `src/omniclaude/nodes/` directories.
All new node handlers go directly to omnimarket.

---

## See Also

- `omnimarket` (OmniNode-ai) — canonical home for workflow packages
- [Adding a Skill](../guides/adding-a-skill.md) — step-by-step skill creation guide
- [omniclaude charter](omniclaude-repo-charter.md) — full ownership boundary declaration
