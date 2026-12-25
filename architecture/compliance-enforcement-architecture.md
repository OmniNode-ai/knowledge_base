---
type: architecture
status: accepted
date: "2026-06-24"
title: "Compliance Enforcement Architecture"
topics: ["omniclaude", "compliance", "hooks"]
refs: []
---

# Compliance Enforcement Architecture

Status: the UserPromptSubmit script that drives this pipeline is present in the omniclaude repository but is not registered in the plugin's hooks configuration, so it does not run in a standard install. This page documents the design as implemented in that script.

---

## Overview

The compliance enforcement system detects pattern violations in code written during a Claude Code session and surfaces them as advisory messages on the next user prompt. The pipeline spans two hooks and an asynchronous Kafka loop:

1. **PostToolUse** detects tool usage that may involve code writing and emits a compliance evaluation request to Kafka.
2. **omniintelligence** (external service) evaluates the code against known patterns and emits a compliance result.
3. **compliance_result_subscriber.py** (background thread in this repo) consumes the compliance result and writes PatternAdvisory objects to a temp file.
4. **UserPromptSubmit** reads and clears the temp file, formats the advisories as markdown, and injects them into `additionalContext`.

The system is strictly informational. Advisories tell Claude "these patterns may apply" but never block execution.

---

## Pipeline Diagram

```
PostToolUse hook (tool completes)
    │
    ├─ [ASYNC background] pattern_enforcement.py
    │     Checks tool_name, file extension, per-pattern session cooldown
    │     │
    │     └─► emit_event("compliance.evaluate", {...})
    │              → onex.cmd.omniintelligence.compliance-evaluate.v1
    │              payload: {source_path, content, content_sha256, language, ...}
    │
    │  [PostToolUse exits 0 — compliance eval is backgrounded]
    │
    ▼
omniintelligence (external service, separate repo)
    │  Subscribes to compliance-evaluate.v1
    │  Evaluates the file against the applicable patterns omniclaude attached, using an LLM client
    │  Produces ModelComplianceResult with violations list
    │
    └─► emit to onex.evt.omniintelligence.compliance-evaluated.v1
           payload: {session_id, violations: [{pattern_id, violated, confidence, ...}]}

compliance_result_subscriber.py (background worker, started by the runtime lifecycle)
    │  Kafka consumer group: "omniclaude-compliance-subscriber.v1"
    │  auto_offset_reset="latest" (new events only)
    │  enable_auto_commit=True
    │
    │  Per message:
    │    1. _parse_compliance_result(raw_bytes)
    │    2. violations_to_advisories(violations)
    │         Filter: violated == True only
    │         Transform to PatternAdvisory format
    │    3. save_advisories(session_id, advisories)
    │         → /tmp/omniclaude-advisory-{uid}/{session_sha256_16}.json
    │         Atomic write (temp file + rename)
    │         Merge with existing advisories (dedup by pattern_id)
    │
    │  [Background thread — never blocks UserPromptSubmit or PostToolUse]

Next UserPromptSubmit
    │
    ├─ pattern_advisory_formatter.load_and_clear_advisories(session_id)
    │     Reads /tmp/omniclaude-advisory-{uid}/{session_sha256_16}.json
    │     Deletes file immediately after reading (consume-once semantics)
    │     Discards advisories older than 1 hour
    │     Returns at most 5 advisories per turn
    │
    ├─ format_advisories_markdown(advisories)
    │     ## Pattern Advisory
    │     - **PatternName** (85% confidence): Message text.
    │     - **AnotherPattern** (72% confidence): Another message.
    │
    └─► Injected into additionalContext (Claude sees it on this turn)
```

---

## Component Details

### PostToolUse: `pattern_enforcement.py`

Runs in the PostToolUse hook's async background. Evaluates whether the completed tool call warrants a compliance check:
- Is the tool a file-writing tool (Write, Edit, etc.)?
- Does the file have a language extension worth analyzing?
- Has the cooldown period (30 minutes, per pattern per session) elapsed since the last compliance check for this pattern?

When all conditions are met, emits `compliance.evaluate` to `onex.cmd.omniintelligence.compliance-evaluate.v1` with the file path, file content, content hash, language, applicable patterns, and session/correlation IDs. The cooldown prevents flooding the compliance pipeline on rapid edits. The trigger is the Write/Edit branch of `post-tool-use-quality.sh`, which runs only when both `ENABLE_PATTERN_ENFORCEMENT=true` and `ENABLE_LOCAL_INFERENCE_PIPELINE=true` (both default to false).

The `compliance.evaluate` topic is a `cmd.omniintelligence.*` topic (restricted access). The payload carries the file content (capped at 32 KB) with its SHA-256, so the evaluator can reproduce the check.

### `compliance_result_subscriber.py`

A blocking Kafka consumer loop started by the runtime lifecycle as the `compliance-subscriber` worker. Key design decisions:

- `auto_offset_reset="latest"`: only processes events emitted after the subscriber starts; historical compliance results from previous sessions are ignored.
- `enable_auto_commit=True`: fire-and-forget acknowledgment. If the subscriber crashes and restarts, some advisories may be re-delivered and deduplicated by `save_advisories()`.
- `max_poll_records=50`: batch processing cap to avoid unbounded memory use.
- `poll_timeout_ms=1000`: 1-second poll interval keeps CPU overhead low.

On Kafka unavailability, the consumer retries with a 1-second backoff. When `kafka-python` is not installed, the subscriber exits immediately with a WARNING and advisory injection is silently disabled for the session.

### `violations_to_advisories()`

Transforms the `violations` list from `ModelComplianceResult` into the internal `PatternAdvisory` format consumed by `pattern_advisory_formatter.py`. Only entries where `violated=True` are included. The `status` field is set to `"validated"` to match the advisory consumer's expectations.

Validation rules applied per violation:
- `confidence` must be a finite float in [0.0, 1.0]
- Either `pattern_id` or `pattern_signature` must be non-empty
- Non-dict entries are skipped silently

### `pattern_advisory_formatter.py`

Handles persistence and formatting. Two operations are exposed:

**`save_advisories(session_id, advisories)`** (called from PostToolUse path):
- Creates `/tmp/omniclaude-advisory-{uid}/` if needed (mode 0o700)
- Session ID is hashed with SHA-256 and truncated to 16 hex chars to prevent path traversal
- Merges with any existing advisories for this session (multiple PostToolUse calls between prompts accumulate)
- Deduplicates by `pattern_id` (entries without `pattern_id` always kept)
- Caps at 2x `_MAX_ADVISORIES_PER_TURN` (10) on save; trimmed to 5 on load
- Atomic write: temp file + `Path.replace()` to prevent partial reads

**`load_and_clear_advisories(session_id)`** (called from UserPromptSubmit path):
- Reads and immediately unlinks the advisory file (consume-once)
- Discards advisories older than 1 hour (`written_at` timestamp)
- Returns at most 5 advisories

There is a documented race between save (async PostToolUse background) and load (sync UserPromptSubmit). An advisory written between the read and the unlink may be lost. This is acceptable per the design principle: data loss is tolerable, UI freeze is not.

---

## ENFORCEMENT_MODE

Advisories are always informational; there is no mode switch for advisory presentation. `ENFORCEMENT_MODE` is read only to classify sessions as treatment or control.

---

## Advisory File Format

```json
{
  "advisories": [
    {
      "pattern_id": "ARCH-002",
      "pattern_signature": "Direct Kafka Import",
      "domain_id": "architecture",
      "confidence": 0.91,
      "status": "validated",
      "message": "Kafka should be imported only via the emit daemon, not directly."
    }
  ],
  "written_at": 1708300000.0
}
```

The file lives at: `/tmp/omniclaude-advisory-{uid}/{sha256(session_id)[:16]}.json`

Stale cleanup runs when `cleanup_stale_files()` is called: files older than 24 hours are removed.

---

## Failure Modes

| Failure | Behavior |
|---------|----------|
| `kafka-python` not installed | Subscriber exits with WARNING, no advisories for session |
| Kafka unavailable | Subscriber retries with 1s backoff |
| `compliance-evaluate` topic emit fails | Silently dropped (PostToolUse background) |
| Malformed compliance-evaluated payload | Skipped, logged at DEBUG |
| `violated=False` for all violations | `violations_to_advisories` returns empty list, nothing saved |
| Advisory file write fails | Returns `False`, no advisory for this turn |
| Advisory file race (save vs. load) | Advisory may be lost (acceptable per design) |
| Advisory file stale (>1 hour) | Discarded by `load_and_clear_advisories` |
| `pattern_advisory_formatter` not importable | `compliance_result_subscriber` logs DEBUG, returns `False` |

---

## Key Files

| File | Role |
|------|------|
| `src/omniclaude/hooks/lib/compliance_result_subscriber.py` | Kafka consumer, violation → advisory transform, persistence (moved from `plugins/onex/hooks/lib/`) |
| `plugins/onex/hooks/lib/pattern_advisory_formatter.py` | Advisory persistence, formatting, UserPromptSubmit read |
| `plugins/onex/hooks/lib/pattern_enforcement.py` | PostToolUse compliance trigger |
| `src/omniclaude/hooks/topics.py` (`COMPLIANCE_EVALUATE`, `COMPLIANCE_EVALUATED`) | Kafka topic definitions |
