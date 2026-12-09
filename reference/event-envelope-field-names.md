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

Messages on the ONEX event bus travel in an envelope, `ModelEventEnvelope[T]`, defined in `omnibase_core` at `src/omnibase_core/models/events/model_event_envelope.py`. The field names below are the names that model declares. Use them exactly: the model is `extra="forbid"`, so a field it does not declare is rejected with a validation error, not ignored.

How the envelope is built and carried through the runtime is described in [Envelope Flow Architecture](../architecture/onex-envelope-flow-architecture.md).

## Fields of `ModelEventEnvelope[T]`

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `payload` | `T` | required | The wrapped message |
| `envelope_id` | `UUID` | new `uuid4()` | Unique id of this envelope |
| `envelope_timestamp` | `datetime` | now, UTC | When the envelope was created |
| `correlation_id` | `UUID \| None` | `None` | Correlation id for request tracing |
| `parent_envelope_id` | `UUID \| None` | `None` | `envelope_id` of the envelope whose consumption caused this one; `None` means the start of a chain. Must not equal `envelope_id` |
| `source_tool` | `str \| None` | `None` | Tool that created the event |
| `target_tool` | `str \| None` | `None` | Intended recipient tool |
| `metadata` | `ModelEnvelopeMetadata` | empty | Tracing ids, headers and tags (see below) |
| `security_context` | `ModelSecurityContext \| None` | `None` | Security context for the event |
| `event_type` | `str \| None` | `None` | Routing key for the payload |
| `payload_type` | `str \| None` | `None` | Class name of the payload model |
| `payload_schema_version` | `ModelSemVer \| None` | `None` | Schema version of the payload type |
| `priority` | `int`, 1 to 10 | `5` | 10 is highest |
| `timeout_seconds` | `int \| None`, greater than 0 | `None` | Timeout in seconds |
| `retry_count` | `int`, 0 or more | `0` | 0 is the first attempt |
| `request_id` | `UUID \| None` | `None` | Request id for tracing |
| `trace_id` | `UUID \| None` | `None` | Distributed trace id |
| `span_id` | `UUID \| None` | `None` | Trace span id |
| `tenant_id` | `str \| None` | `None` | Tenant the event belongs to. Attribution only, not proof of access. A blank string is rejected |
| `producer` | `str \| None` | `None` | Node that produced the event. Attribution only. A blank string is rejected |
| `provenance` | `ModelEventProvenance \| None` | `None` | Where the emitter ran: `lane`, `lane_kind`, `host`, `install_source`, `revision`. Left out of the serialized form when unset |
| `onex_version` | `ModelSemVer` | `1.0.0` | ONEX standard version |
| `envelope_version` | `ModelSemVer` | `2.4.0` | Envelope schema version |

### `metadata`

`ModelEnvelopeMetadata` (`src/omnibase_core/models/core/model_envelope_metadata.py`) has `trace_id`, `span_id`, `parent_span_id` and `request_id` (all `str | None`), and `headers` and `tags` (both `dict[str, str]`). Unlike the envelope, it is `extra="ignore"`: a key it does not declare is dropped without an error. A `message_category` entry in `tags` (`event`, `command` or `intent`) tells `infer_category()` what kind of message the envelope holds.

## Compatibility between releases

Because the envelope refuses undeclared fields, a consumer on an `omnibase_core` release that predates a field rejects an envelope that carries it. `envelope_version` is raised when a field is added so a reader can tell. Producers and consumers that share a bus must therefore run releases that declare the same fields.

## Names that belong to other models

- `causation_id`, `message_id`, `emitted_at` and `entity_id` are fields of `ModelEnvelope` (`src/omnibase_core/models/common/model_envelope.py`), a separate payload-less tracing model. They are not fields of `ModelEventEnvelope`, which rejects them. The causal link between bus messages is `parent_envelope_id`.
- Names such as `entity_id` or `session_id` may appear inside a payload as ordinary domain fields. That is unrelated to the envelope. The runtime uses `entity_id`, `node_id`, `session_id` or `correlation_id` on a payload, in that order, as the partition key for the output event.

## Example producer

The Claude Code hook publisher in `omniclaude` (`src/omniclaude/handlers/handler_hook_local_bus_publish.py`) posts an envelope as plain JSON to the host's local bus proxy (an HTTP proxy in front of the bus). Its `build_body` function builds a request body whose record value is this envelope:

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

## References

- `omnibase_core`: `src/omnibase_core/models/events/model_event_envelope.py`
- `omnibase_core`: `src/omnibase_core/models/core/model_envelope_metadata.py`
- `omnibase_core`: `src/omnibase_core/models/common/model_envelope.py`
- `omniclaude`: `src/omniclaude/handlers/handler_hook_local_bus_publish.py`
