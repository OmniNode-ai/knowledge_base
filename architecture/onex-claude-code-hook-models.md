---
type: architecture
status: accepted
date: "2026-09-02"
title: "Claude Code Hooks Architecture"
topics:
  - omnibase-core
  - claude
  - code
  - hook
  - models
refs: []
---

<!-- Migrated from omnibase_core:docs/architecture/CLAUDE_CODE_HOOKS.md on 2026-09-02 -->

# Claude Code Hooks Architecture

**Why in core?** These hook models are part of the shared contract surface used by multiple repos (omniclaude produces the events and omniintelligence consumes them). They define the canonical event types for Claude Code integration.

---

## Hook Event Types

| Event | Value | Purpose | Category |
|-------|-------|---------|----------|
| `SESSION_START` | `SessionStart` | Session initialization | Session lifecycle |
| `SESSION_END` | `SessionEnd` | Session terminated | Session lifecycle |
| `USER_PROMPT_SUBMIT` | `UserPromptSubmit` | Prompt submission | Prompt |
| `PRE_TOOL_USE` | `PreToolUse` | Before tool execution | Agentic loop |
| `PERMISSION_REQUEST` | `PermissionRequest` | Permission requested for a tool | Agentic loop |
| `POST_TOOL_USE` | `PostToolUse` | After successful tool execution | Agentic loop |
| `POST_TOOL_USE_FAILURE` | `PostToolUseFailure` | After failed tool execution | Agentic loop |
| `SUBAGENT_START` / `SUBAGENT_STOP` | `SubagentStart` / `SubagentStop` | Subagent lifecycle | Agentic loop |
| `NOTIFICATION` | `Notification` | Async notification, can occur at any point | Async |
| `STOP` | `Stop` | Session stopping | Session lifecycle |
| `PRE_COMPACT` | `PreCompact` | Before context compaction | Session lifecycle |

---

## Hook Event Model

```python
class ModelClaudeCodeHookEvent(BaseModel):
    event_type: EnumClaudeCodeHookEventType
    session_id: str
    correlation_id: UUID | None
    timestamp_utc: datetime  # Must be timezone-aware
    payload: ModelClaudeCodeHookEventPayload
    agent_source: EnumAgentSource  # defaults to CLAUDE
```

---

## Lifecycle Flow

```
SessionStart → UserPromptSubmit → [PreToolUse → PermissionRequest → PostToolUse | PostToolUseFailure, SubagentStart/SubagentStop]* → Stop → PreCompact → SessionEnd

Notification can occur at any point.
```

---

## Key Files

| Purpose | Location |
|---------|----------|
| Hook event type enum | `src/omnibase_core/enums/hooks/claude_code/enum_claude_code_hook_event_type.py` |
| Hook event model | `src/omnibase_core/models/hooks/claude_code/model_claude_code_hook_event.py` |
| Hook payload model | `src/omnibase_core/models/hooks/claude_code/model_claude_code_hook_event_payload.py` |

---

## Related Documentation

- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Hook Data Flow](hook-data-flow.md)
