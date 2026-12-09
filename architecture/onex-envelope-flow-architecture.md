---
type: architecture
status: accepted
date: "2026-09-02"
title: "Envelope Flow Architecture"
topics:
  - omnibase-core
  - envelope
  - flow
  - architecture
refs: []
---

# Envelope Flow Architecture

## What this page covers

Messages on the ONEX event bus travel inside an **envelope**: a wrapper that carries the message body (the *payload*) together with identifiers for tracing, correlation and attribution. This page explains which envelope model the platform uses, where in the system the envelope is handled, and what happens to it between the moment a node consumes a message and the moment it publishes the next one.

The short version: the envelope is a transport concern. The shared runtime unwraps it before a handler runs and builds a new one after the handler returns. Handler code in the canonical shape works with typed request and result models and never touches the envelope.

## The event envelope: `ModelEventEnvelope[T]`

The envelope that travels on the bus is `ModelEventEnvelope[T]`, defined in `omnibase_core` at `src/omnibase_core/models/events/model_event_envelope.py`. It is a generic Pydantic model (a subclass of `BaseModel` and `MixinLazyEvaluation`): `T` is the payload type. Its first fields (abridged):

```python
model_config = ConfigDict(extra="forbid")

payload: T = Field(default=..., description="The wrapped event payload")
envelope_id: UUID = Field(default_factory=uuid4, ...)
envelope_timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC), ...)
correlation_id: UUID | None = Field(default=None, ...)
parent_envelope_id: UUID | None = Field(default=None, ...)
```

Its fields fall into a few groups:

| Group | Fields |
|-------|--------|
| Identity | `envelope_id`, `envelope_timestamp` |
| Correlation and causation | `correlation_id`, `parent_envelope_id` |
| Routing and typing | `source_tool`, `target_tool`, `event_type`, `payload_type`, `payload_schema_version` |
| Quality of service | `priority` (1 to 10, 10 is highest, default 5), `timeout_seconds`, `retry_count` |
| Tracing | `request_id`, `trace_id`, `span_id`, and `metadata` (a `ModelEnvelopeMetadata`) |
| Security and attribution | `security_context`, `tenant_id`, `producer`, `provenance` |
| Versioning | `onex_version`, `envelope_version` |

The full field table, with types and defaults, is in [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md).

Three properties of the model matter to anyone producing or consuming envelopes:

- **Unknown fields are refused.** The model is `extra="forbid"`. Passing a field the model does not declare raises a validation error instead of being silently dropped.
- **Newer fields break older readers.** Because of `extra="forbid"`, a consumer pinned to an `omnibase_core` release that does not declare a field rejects an envelope that carries it. The model records its schema version in `envelope_version`, which is raised when a field is added, for this reason. The `provenance` field is left out of the serialized form entirely when it is unset, so an unstamped envelope stays readable by older consumers.
- **An envelope cannot be its own cause.** A validator refuses an envelope whose `parent_envelope_id` equals its own `envelope_id`. `tenant_id` and `producer` refuse a blank string: a producer with no value omits the field.

The model also offers methods that return a modified copy (`with_correlation_id`, `with_metadata`, `with_security_context`, `set_routing`, `with_tracing`, `with_priority`, `increment_retry_count`), readers (`extract_payload`, `is_correlated`, `is_high_priority`, `is_expired`, `is_retry`, `has_trace_context`, `get_trace_context`), and `infer_category()`, which classifies the message as an event, command or intent from a `message_category` tag in `metadata.tags` or, failing that, from the payload class name.

`metadata` is a separate model, `ModelEnvelopeMetadata` (`src/omnibase_core/models/core/model_envelope_metadata.py`), with `trace_id`, `span_id`, `parent_span_id`, `request_id`, `headers` and `tags`. Unlike the envelope, it is `extra="ignore"`: keys it does not declare are dropped without an error.

## The tracing envelope: `ModelEnvelope`

`omnibase_core` also exports a second, smaller model, `ModelEnvelope`, at `src/omnibase_core/models/common/model_envelope.py`. It carries no payload. Its fields are `message_id`, `correlation_id` (required), `causation_id`, `emitted_at` and `entity_id` (required, up to 512 characters). It is frozen and `extra="forbid"`.

It comes with helpers for building and checking causation chains:

```python
from uuid import uuid4

from omnibase_core.models.common.model_envelope import (
    ModelEnvelope,
    validate_causation_chain,
)

root = ModelEnvelope.create_root(correlation_id=uuid4(), entity_id="node-123")
child = root.create_child()          # same correlation_id, causation_id = root.message_id
child.is_caused_by(root)             # True
validate_causation_chain([root, child])  # True
```

The runtime path described below does not use this model: no module under `src/` in `omnibase_infra`, `omnimarket` or `omniclaude` imports it. Only `omnibase_spi` refers to it, in the signatures of two protocols (the event bus mixin and the event projector). Causation on the bus is recorded on `ModelEventEnvelope` through `parent_envelope_id`, not through `ModelEnvelope.causation_id`.

## The envelope stays out of handlers

A node's business logic lives in a **handler**: a class whose entry point is one method, in the canonical shape `handle(self, request: ModelX) -> ModelY`. The handler receives a validated request model and returns a result model. It does not see the envelope.

A real example is the ADR draft renderer in `omnimarket`, `src/omnimarket/nodes/node_adr_draft_generation_compute/`. The relevant part of its contract names the handler, its request model and its topics:

```yaml
handler:
  module: omnimarket.nodes.node_adr_draft_generation_compute.handlers.handler_adr_generation
  class: HandlerADRGeneration
  input_model: omnimarket.nodes.node_adr_draft_generation_compute.models.model_generation_request.ModelADRGenerationRequest

event_bus:
  subscribe_topics:
    - onex.cmd.omnimarket.adr-draft-generation-start.v1
  publish_topics:
    - onex.evt.omnimarket.adr-draft-generation-completed.v1
```

and the handler itself is plain typed code:

```python
class HandlerADRGeneration:
    def handle(self, request: ModelADRGenerationRequest) -> ModelADRGenerationResult:
        ...
```

This boundary is checked mechanically. The handler-shape rules in `omnibase_core` (`src/omnibase_core/validation/contracts/handler_shape.validation.yaml`) include `envelope_in_core`, which rejects a handler module (a `handler_*.py` file, or a module with a `Handler*` class or a `handle` method) that references `ModelEventEnvelope`, and `noncanonical_handle`, which requires a handler's `handle` to take no parameter, keyword arguments, or one typed request. In `omnimarket`, `scripts/ci/canonical_handler_shape_baseline.py` holds the list of nodes whose handlers do not yet have this shape.

## How a message flows through the runtime

The runtime that does this work lives in `omnibase_infra`, under `src/omnibase_infra/runtime/`. In the order a message meets it:

1. **Subscription.** The runtime reads `event_bus.subscribe_topics` from each node's contract and subscribes on the node's behalf (`event_bus_subcontract_wiring.py`, and the contract auto-wiring in `auto_wiring/handler_wiring.py`). Nodes never create consumers or producers themselves. Topics follow the pattern `onex.{kind}.{producer}.{event-name}.v{n}` and carry no environment prefix. The consumer group name has the form `{environment}.{service}.{node_name}.{purpose}.{version}` (purpose is `consume` for a normal subscription); `EventBusKafka` appends `.__t.{topic}`, so each topic gets its own group.
2. **Dispatch.** Each received message goes to the `MessageDispatchEngine` (`message_dispatch_engine.py`), which routes it to the matching handler.
3. **Unwrapping.** The dispatch callback built in `auto_wiring/handler_wiring.py` validates the payload into the request model (the `event_model` of the contract's handler-routing entry, or else the type `handle` declares) and calls the handler with that model alone. A handler whose `handle` still declares an envelope parameter receives an envelope instead; that is the older shape the handler-shape rules flag.
4. **Classifying the result.** The returned value is sorted by the node's archetype: a REDUCER's returned models become projections (writes to a read model) unless the model is one of the contract's declared published events, a single returned model becomes an output event, a returned sequence becomes several output events, and a `ModelHandlerOutput` is unpacked into its events, intents and projections.
5. **Applying the result.** `DispatchResultApplier` (`service_dispatch_result_applier.py`) applies it in a fixed order: projections first, then intents (handed to the intent executor), then output events. If a projection write fails, the applier raises and publishes nothing.
6. **Wrapping and publishing.** For each output event the applier builds a new `ModelEventEnvelope`:

```python
output_envelope: ModelEventEnvelope[BaseModel] = ModelEventEnvelope(
    envelope_id=deterministic_id,
    payload=publish_payload,
    correlation_id=effective_correlation_id,
    envelope_timestamp=self._clock(),
    parent_envelope_id=edge,
    tenant_id=carried_tenant_id,
)
```

   - `envelope_id` is `uuid5(correlation_id, "<event class name>:<index>")`, so a redelivered input produces the same output ids and consumers can de-duplicate.
   - `correlation_id` is carried over from the consumed message. If none is available a new one is generated; the deterministic ids then no longer de-duplicate.
   - `parent_envelope_id` is the `envelope_id` of the consumed envelope. The runtime sets it; no handler does. `None` means the event was not caused by a consumed message and starts a new chain.
   - `tenant_id` is copied from the consumed envelope, never invented.
   - The message key used for partitioning is the first of `entity_id`, `node_id`, `session_id` or `correlation_id` found on the payload, so events about the same entity stay in order.
   - The topic comes from the contract: a topic the event itself names, otherwise the contract's mapping from event class to topic, otherwise the node's declared output topic.

## What you can rely on, and the current limits

- A canonical handler can be tested without a bus: build the request model, call `handle`, inspect the result.
- An envelope the runtime publishes in response to a consumed message carries that message's `correlation_id` and names the consumed envelope as its direct cause in `parent_envelope_id`.
- Producers and consumers must run compatible `omnibase_core` releases, because unknown envelope fields are refused rather than ignored.
- `ModelEnvelopeMetadata` silently drops unknown keys, unlike the envelope itself. Its tracing ids are strings, while the envelope's own `trace_id`, `span_id` and `request_id` are UUIDs.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md): the handler shape, the bus and contracts in context
- [Event-Driven Architecture](onex-event-driven-architecture.md): topics, archetype output rules, intents and failure handling
- [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md): every envelope field with its type
