---
type: reference
status: current
date: "2026-06-24"
title: "Event Envelope Canonical Field Names"
topics: ["onex", "event-envelope", "standards"]
refs: []
---

# Event Envelope Canonical Field Names

## Summary

The envelope that travels on the ONEX event bus is `ModelEventEnvelope[T]`, defined in `omnibase_core` at `src/omnibase_core/models/events/model_event_envelope.py`. The field names below are the names that model declares. Use them exactly: the model is `extra="forbid"`, so a field it does not declare is rejected with a validation error, not ignored.

How the envelope is built and carried through the runtime is described in [Envelope Flow Architecture](../architecture/onex-envelope-flow-architecture.md).

## Field names of `ModelEventEnvelope[T]`

Besides `payload`, the wrapped message of type `T`, the envelope declares these fields:

- Identity: `envelope_id`, `envelope_timestamp`
- Correlation and causation: `correlation_id`, `parent_envelope_id`
- Routing and typing: `source_tool`, `target_tool`, `event_type`, `payload_type`, `payload_schema_version`
- Quality of service: `priority`, `timeout_seconds`, `retry_count`
- Tracing: `request_id`, `trace_id`, `span_id`, `metadata`
- Security and attribution: `security_context`, `tenant_id`, `producer`, `provenance`
- Versioning: `onex_version`, `envelope_version`

`metadata` is a separate model, `ModelEnvelopeMetadata` (`src/omnibase_core/models/core/model_envelope_metadata.py`). A `message_category` entry in its `tags` (`event`, `command` or `intent`) tells `infer_category()` what kind of message the envelope holds.

`causation_id`, `message_id`, `emitted_at` and `entity_id` are fields of `ModelEnvelope` (`src/omnibase_core/models/common/model_envelope.py`), a separate payload-less tracing model. They are not fields of `ModelEventEnvelope`, which rejects them. The causal link between bus messages is `parent_envelope_id`.

## Example producer

From `omniclaude`, `src/omniclaude/handlers/handler_hook_local_bus_publish.py`:

```python
envelope = {
    "envelope_id": str(uuid.uuid4()),
    "envelope_timestamp": fired_at,
    "event_type": contract["command_topic"],
    "source_tool": contract["source_tool"],
    "payload": {
        "event_type": request.event_type,
        "correlation_id": correlation_id,
        "payload": payload,
    },
}
```

Every top-level key is an envelope field. This producer puts `correlation_id` inside the payload rather than at the top level of the envelope.

## Current limits

- `omnibase_core`: because the envelope refuses undeclared fields, a consumer on an `omnibase_core` release that predates a field rejects an envelope that carries it; `envelope_version` is raised when a field is added so a reader can tell.
- `omnibase_core`: unlike the envelope, `ModelEnvelopeMetadata` is `extra="ignore"`, so a key it does not declare is dropped without an error.

## References

- `omnibase_core`: `src/omnibase_core/models/events/model_event_envelope.py`
- `omnibase_core`: `src/omnibase_core/models/core/model_envelope_metadata.py`
- `omnibase_core`: `src/omnibase_core/models/common/model_envelope.py`
- `omniclaude`: `src/omniclaude/handlers/handler_hook_local_bus_publish.py`
