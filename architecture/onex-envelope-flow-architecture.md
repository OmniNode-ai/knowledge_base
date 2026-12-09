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

## What it is

The envelope that travels on the bus is `ModelEventEnvelope[T]`, defined in `omnibase_core`. It is a generic Pydantic model (a subclass of `BaseModel` and `MixinLazyEvaluation`): `T` is the payload type. Next to the payload it carries fields for identity, correlation and causation, routing and typing, quality of service, tracing, security and attribution, and versioning. The field names are listed in [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md).

The envelope is a transport concern. The shared runtime unwraps it before a handler runs and builds a new one after the handler returns.

## How it works

An example node is the ADR draft renderer in `omnimarket`, `src/omnimarket/nodes/node_adr_draft_generation_compute/`. From its `contract.yaml`:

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

The handler itself is plain typed code:

```python
class HandlerADRGeneration:
    def handle(self, request: ModelADRGenerationRequest) -> ModelADRGenerationResult:
        ...
```

The runtime that does the envelope work lives in `omnibase_infra`, under `src/omnibase_infra/runtime/`. In the order a message meets it:

1. **Subscription.** The runtime reads `event_bus.subscribe_topics` from each node's contract and subscribes on the node's behalf.
2. **Dispatch.** Each received message goes to the `MessageDispatchEngine`, which routes it to the matching handler.
3. **Classifying the result.** The returned value is sorted by the node's archetype: a REDUCER's returned models become projections (writes to a read model) unless the model is one of the contract's declared published events, a single returned model becomes an output event, a returned sequence becomes several output events, and a `ModelHandlerOutput` is unpacked into its events, intents and projections.
4. **Applying the result.** `DispatchResultApplier` applies it in a fixed order: projections first, then intents (handed to the intent executor), then output events.
5. **Wrapping and publishing.** For each output event the applier builds a new `ModelEventEnvelope`. Its `envelope_id` is `uuid5(correlation_id, "<event class name>:<index>")`, so a redelivered input produces the same output ids and consumers can de-duplicate. Its `parent_envelope_id` is the `envelope_id` of the consumed envelope; the runtime sets it, no handler does. The message key used for partitioning is the first of `entity_id`, `node_id`, `session_id` or `correlation_id` found on the payload, and the topic is a topic the event itself names, otherwise the contract's mapping from event class to topic, otherwise the node's declared output topic.

## Where it lives

- `omnibase_core`: `src/omnibase_core/models/events/model_event_envelope.py` (the envelope) and `src/omnibase_core/models/core/model_envelope_metadata.py` (its `metadata` model).
- `omnibase_infra`: `src/omnibase_infra/runtime/message_dispatch_engine.py` and `src/omnibase_infra/runtime/service_dispatch_result_applier.py`.

## Current limits

- `omnibase_core`: because the envelope is `extra="forbid"`, a consumer pinned to an `omnibase_core` release that does not declare a field rejects an envelope that carries it.
- `omnibase_core`: `ModelEnvelopeMetadata` silently drops unknown keys, unlike the envelope itself.
- `omnibase_core`: the smaller, payload-less `ModelEnvelope` (`src/omnibase_core/models/common/model_envelope.py`) is not used by the runtime path above, which records causation on `ModelEventEnvelope` through `parent_envelope_id`.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md): the handler shape, the bus and contracts in context
- [Event-Driven Architecture](onex-event-driven-architecture.md): topics, archetype output rules, intents and failure handling
- [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md): every envelope field with its type
