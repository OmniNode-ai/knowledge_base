---
type: architecture
status: accepted
date: "2026-09-02"
title: "Event-Driven Architecture -- omnibase_core"
topics:
  - omnibase-core
  - event
  - driven
  - architecture
refs: []
---

# Event-Driven Architecture -- omnibase_core

## What it is

This page covers what a developer meets when a node uses the ONEX event bus: topic names, the bus interfaces, what each node archetype may output, how intents are handed on, and the delivery guarantees.

How a single message is unwrapped, handed to a handler and re-wrapped is covered in [Envelope Flow Architecture](onex-envelope-flow-architecture.md).

## How it works

1. **Topic names.** Topic names follow one pattern, checked in `omnibase_core` (`src/omnibase_core/topics.py`): `onex.{kind}.{producer}.{event-name}.v{n}`. `kind` is one of `cmd` (a command: a request for something to be done), `evt` (an event: a fact that happened), `intent` (a described side effect for another node to carry out), `snapshot`, or `dlq` (a dead-letter topic). The [ONEX topic taxonomy](../reference/onex-topic-taxonomy.md) lists the naming rules in more detail.
2. **Topics in the contract.** The runtime in `omnibase_infra` reads `event_bus.subscribe_topics` from each node's contract and subscribes on the node's behalf. The `event_bus` block is the `ModelEventBusSubcontract` model in `omnibase_core`. From `omnimarket`, `src/omnimarket/nodes/node_adr_draft_generation_compute/contract.yaml`:

   ```yaml
   event_bus:
     subscribe_topics:
       - onex.cmd.omnimarket.adr-draft-generation-start.v1
     publish_topics:
       - onex.evt.omnimarket.adr-draft-generation-completed.v1
   ```

3. **The bus interfaces.** `omnibase_core` splits the bus interface into small protocols so a component can ask for only what it needs: `ProtocolEventBusPublisher`, `ProtocolEventBusSubscriber` and `ProtocolEventBusLifecycle`. `omnibase_infra` has the Kafka-backed and in-memory implementations, `EventBusKafka` and `EventBusInmemory`. For tests that need publishing and subscribing, `EventBusInmemory` implements the same protocols as the Kafka bus.
4. **Message kinds.** `EnumMessageCategory` in `omnibase_core` has the members `EVENT`, `COMMAND` and `INTENT`, and the same module defines `EnumExecutionShape`, the allowed routes from a message kind to a node archetype. See [Canonical Execution Shapes](onex-canonical-execution-shapes.md) for examples.
5. **What each archetype may output.** Each archetype may produce only certain kinds of output. `ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`) enforces this in a validator and raises a contract-violation error otherwise. Under these rules a reducer does not publish events or emit intents, and ORCHESTRATOR is the only archetype whose `ModelHandlerOutput` may carry intents. A *projection* is a write to a read model, the state other parts of the system query.
6. **Intents.** An intent describes a side effect without performing it. When a dispatch produces intents, `DispatchResultApplier` hands them to its intent executor. If intents are produced and no executor is configured, the applier raises an error rather than drop them.
7. **Order of effects.** The applier always works in the same order: projections, then intents, then output events. A failure at an earlier step stops the later ones, so a downstream consumer never sees an event before the writes it depends on.

## Where it lives

- `omnibase_core`: `src/omnibase_core/protocols/event_bus/` (the bus protocols) and `src/omnibase_core/topics.py` (the topic pattern).
- `omnibase_infra`: `src/omnibase_infra/event_bus/` (`event_bus_kafka.py`, `event_bus_inmemory.py`) and `src/omnibase_infra/runtime/service_dispatch_result_applier.py`.

## Current limits

- `omnibase_infra`: delivery is at least once, so a message can arrive more than once, after a redelivery or a retry.
- `omnibase_infra`: output events get a deterministic `envelope_id`, `uuid5(correlation_id, "<event class name>:<index>")`, so a consumer can drop repeats by id.
- `omnibase_infra`: order holds only within a partition, and an output event with none of `entity_id`, `node_id`, `session_id` or `correlation_id` on its payload has no key and no ordering guarantee.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Envelope Flow Architecture](onex-envelope-flow-architecture.md)
- [Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md)
- [ONEX topic taxonomy](../reference/onex-topic-taxonomy.md)
- [ONEX Terminology](../reference/onex-terminology.md): definitions of event, intent, projection and the archetypes
