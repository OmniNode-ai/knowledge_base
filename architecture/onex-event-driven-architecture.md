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

This page covers what a developer meets when a node uses the ONEX event bus: the bus interfaces, how intents are handed on, and the delivery guarantees.

How a single message is unwrapped, handed to a handler and re-wrapped is covered in [Envelope Flow Architecture](onex-envelope-flow-architecture.md).

## How it works

1. **Topics in the contract.** The runtime in `omnibase_infra` reads `event_bus.subscribe_topics` from each node's contract and subscribes on the node's behalf. The `event_bus` block is the `ModelEventBusSubcontract` model in `omnibase_core`. From `omnimarket`, `src/omnimarket/nodes/node_adr_draft_generation_compute/contract.yaml`:

   ```yaml
   event_bus:
     subscribe_topics:
       - onex.cmd.omnimarket.adr-draft-generation-start.v1
     publish_topics:
       - onex.evt.omnimarket.adr-draft-generation-completed.v1
   ```

2. **The bus interfaces.** `omnibase_core` splits the bus interface into small protocols so a component can ask for only what it needs: `ProtocolEventBusPublisher`, `ProtocolEventBusSubscriber` and `ProtocolEventBusLifecycle`. `omnibase_infra` has the Kafka-backed and in-memory implementations, `EventBusKafka` and `EventBusInmemory`. For tests that need publishing and subscribing, `EventBusInmemory` implements the same protocols as the Kafka bus.
3. **Message kinds.** `EnumMessageCategory` in `omnibase_core` has the members `EVENT`, `COMMAND` and `INTENT`, and the same module defines `EnumExecutionShape`, the allowed routes from a message kind to a node archetype. See [Canonical Execution Shapes](onex-canonical-execution-shapes.md) for examples.
4. **Intents.** An intent describes a side effect without performing it. When a dispatch produces intents, `DispatchResultApplier` hands them to its intent executor. If intents are produced and no executor is configured, the applier raises an error rather than drop them.
5. **Order of effects.** The applier always works in the same order: projections, then intents, then output events. A failure at an earlier step stops the later ones, so a downstream consumer never sees an event before the writes it depends on.

## Where it lives

- `omnibase_core`: `src/omnibase_core/protocols/event_bus/` (the bus protocols).
- `omnibase_infra`: `src/omnibase_infra/event_bus/` (`event_bus_kafka.py`, `event_bus_inmemory.py`) and `src/omnibase_infra/runtime/service_dispatch_result_applier.py`.

## Current limits

- `omnibase_infra`: delivery is at least once, so a message can arrive more than once, after a redelivery or a retry.
- `omnibase_infra`: an output event with none of `entity_id`, `node_id`, `session_id` or `correlation_id` on its payload has no key and no ordering guarantee.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Envelope Flow Architecture](onex-envelope-flow-architecture.md)
- [Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md)
- [ONEX topic taxonomy](../reference/onex-topic-taxonomy.md)
- [ONEX Terminology](../reference/onex-terminology.md): definitions of event, intent, projection and the archetypes
