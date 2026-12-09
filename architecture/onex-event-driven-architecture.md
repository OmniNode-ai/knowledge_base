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

## What this page covers

ONEX nodes exchange messages through the event bus: a node publishes messages and other nodes consume them. This page describes the parts that make that work: how topics are named and declared, the bus interfaces, which kinds of output each node archetype may produce, how intents reach the nodes that carry them out, and what happens when a message cannot be processed.

How a single message is unwrapped, handed to a handler and re-wrapped is covered in [Envelope Flow Architecture](onex-envelope-flow-architecture.md).

## The parts, and where they live

| Part | What it does | Where |
|------|--------------|-------|
| `ModelEventEnvelope[T]` | Wraps messages on the bus with ids, correlation and attribution | `omnibase_core`, `models/events/model_event_envelope.py` |
| Event bus protocols | Interfaces for publishing, subscribing and lifecycle | `omnibase_core`, `protocols/event_bus/` |
| `EventBusKafka`, `EventBusInmemory` | Kafka-backed and in-memory bus implementations | `omnibase_infra`, `event_bus/event_bus_kafka.py`, `event_bus/event_bus_inmemory.py` |
| Subscription wiring | Subscribes to the topics a contract declares and passes messages on | `omnibase_infra`, `runtime/event_bus_subcontract_wiring.py`, `runtime/auto_wiring/handler_wiring.py` |
| `MessageDispatchEngine` | Routes each message to its handler | `omnibase_infra`, `runtime/message_dispatch_engine.py` |
| `DispatchResultApplier` | Writes projections, executes intents, publishes output events | `omnibase_infra`, `runtime/service_dispatch_result_applier.py` |

Paths are relative to each repository's `src/<package>/` directory.

A node does not have to use any of these directly. A node declares what it consumes and produces in its `contract.yaml`, and a canonical handler is a typed method, `handle(self, request: ModelX) -> ModelY`. For a node, the Kafka consumers and producers are created by the runtime in `omnibase_infra`, not by the node.

## Topics

Topic names follow one pattern, checked in `omnibase_core` (`src/omnibase_core/topics.py`):

```
onex.{kind}.{producer}.{event-name}.v{n}
```

`kind` is one of `cmd` (a command: a request for something to be done), `evt` (an event: a fact that happened), `intent` (a described side effect for another node to carry out), `snapshot`, or `dlq` (a dead-letter topic). Topic names carry no environment prefix; the environment is part of the consumer group name instead (see [Envelope Flow Architecture](onex-envelope-flow-architecture.md)).

A node declares its topics in its contract:

```yaml
event_bus:
  subscribe_topics:
    - onex.cmd.omnimarket.adr-draft-generation-start.v1
  publish_topics:
    - onex.evt.omnimarket.adr-draft-generation-completed.v1
```

(from `omnimarket`, `src/omnimarket/nodes/node_adr_draft_generation_compute/contract.yaml`). The `event_bus` block is the `ModelEventBusSubcontract` model in `omnibase_core`, which also has `dlq_topics` and `signed_ingress_topics`. The [ONEX topic taxonomy](../reference/onex-topic-taxonomy.md) lists the naming rules in more detail.

## The event bus protocols

`omnibase_core` splits the bus interface into small protocols so a component can ask for only what it needs:

| Protocol | Methods |
|----------|---------|
| `ProtocolEventBusPublisher` | `publish(topic, key, value, headers=None)`, `publish_envelope(envelope, topic)`, `broadcast_to_environment(command, payload, target_environment=None)`, `send_to_group(command, payload, target_group)` |
| `ProtocolEventBusSubscriber` | `subscribe(topic, node_identity, on_message, *, purpose=...)`, which returns an unsubscribe function, and `start_consuming()` |
| `ProtocolEventBusLifecycle` | `start()`, `shutdown()`, `close()`, `health_check()` |
| `ProtocolEventBus` | All three combined, plus the properties `adapter`, `environment` and `group` |

`omnibase_infra` provides `EventBusKafka`, the Kafka-backed bus, and `EventBusInmemory`, an in-memory bus.

## Message kinds and execution shapes

`EnumMessageCategory` (`src/omnibase_core/enums/enum_execution_shape.py`) has three members: `EVENT`, `COMMAND` and `INTENT`. The same module defines the five allowed routes from a message kind to a node archetype, `EnumExecutionShape`:

| Shape | Meaning |
|-------|---------|
| `EVENT_TO_ORCHESTRATOR` | An event starts or advances a workflow |
| `EVENT_TO_REDUCER` | An event is folded into state |
| `INTENT_TO_EFFECT` | An intent is carried out by an effect node |
| `COMMAND_TO_ORCHESTRATOR` | A command starts a workflow |
| `COMMAND_TO_EFFECT` | A command is executed directly by an effect node |

See [Canonical Execution Shapes](onex-canonical-execution-shapes.md) for examples.

## What each archetype may output

ONEX has four core node archetypes: EFFECT (talks to the outside world), COMPUTE (pure transformation), REDUCER (folds events into state) and ORCHESTRATOR (coordinates multi-step work). Each may produce only certain kinds of output. `ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`) enforces this in a validator and raises a contract-violation error otherwise:

| Archetype | events | intents | projections | result |
|-----------|--------|---------|-------------|--------|
| ORCHESTRATOR | yes | yes | no | no |
| REDUCER | no | no | yes | no |
| EFFECT | yes | no | no | no |
| COMPUTE | no | no | no | required (a void compute may omit it) |

A *projection* is a write to a read model, the state other parts of the system query. Under these rules a reducer does not publish events or emit intents, and ORCHESTRATOR is the only archetype whose `ModelHandlerOutput` may carry intents.

A handler with the canonical signature returns its own result model rather than a `ModelHandlerOutput`. The runtime sorts that return by the archetype the contract declares: a REDUCER's returned models become projections unless the model is one of the contract's declared published events, and for other archetypes a returned model becomes an output event and a returned sequence becomes several. A handler that does return a `ModelHandlerOutput` has it unpacked into events, intents and projections.

## Intents and how they reach effect nodes

An intent describes a side effect without performing it. Core platform intents (registration, persistence, lifecycle) are a typed union in `omnibase_core.models.intents`. For other workflows the general-purpose model is `ModelIntent` (`src/omnibase_core/models/reducer/model_intent.py`), with fields `intent_id`, `intent_type` (a string such as `log_event` or `write`), `target`, `payload`, `priority` (1 to 10, higher is more urgent), `lease_id` and `epoch`. `payload` is typed as `ProtocolIntentPayload`: use one of the typed payload models from `omnibase_core.models.reducer.payloads`.

A contract states which effect node carries out each intent type in an `intent_consumption` block, whose schema is `ModelContractIntentConsumption`. From `omnibase_infra`, `src/omnibase_infra/nodes/node_build_loop_projection_compute/contract.yaml`:

```yaml
intent_consumption:
  intent_routing_table:
    "build_loop.append": "node_build_loop_write_effect"
```

When a dispatch produces intents, `DispatchResultApplier` hands them to its intent executor. If intents are produced and no executor is configured, the applier raises an error rather than drop them.

The applier always works in the same order: projections, then intents, then output events. A failure at an earlier step stops the later ones, so a downstream consumer never sees an event before the writes it depends on.

## When a message cannot be processed

`EventBusSubcontractWiring` (`event_bus_subcontract_wiring.py`) sorts failures into two classes. The contract auto-wiring path (`auto_wiring/handler_wiring.py`) builds its own consume callback with separate retry and dead-letter handling, which this page does not describe.

- **Content errors**: schema validation failures, malformed JSON, configuration errors. Retrying will not help. The default is `dlq_and_commit`: the message is written to a dead-letter topic and its offset is committed.
- **Infrastructure errors**: timeouts, lost connections, unavailable services (`RuntimeHostError` and its subclasses). These may clear on retry. The wiring counts attempts per correlation id against its retry budget and, until the budget is spent, re-raises the error without committing the offset. When the budget is spent, the default is `fail_fast`: the same, without a dead-letter write. A re-raised error does not by itself bring the message back: `EventBusKafka` logs it and commits the offset past the message, unless the message's `retry_count` header has reached its `max_retries` (default 3), in which case the bus dead-letters it.

Both defaults come from `ModelDlqConfig` (`src/omnibase_infra/models/event_bus/model_dlq_config.py`, fields `on_content_error` and `on_infra_exhausted`), and the retry budget from `ModelConsumerRetryConfig` (`model_consumer_retry_config.py` in the same directory: `max_attempts`, `backoff_ms`, `backoff_multiplier`, `backoff_strategy`, `max_backoff_ms`, `jitter_enabled`).

By default a dead-letter topic is derived from the original topic by `get_dlq_topic_for_original` (`src/omnibase_infra/event_bus/topic_constants.py`) and has the form `onex.dlq.*`; a contract can also declare its own `dlq_topics`. A failure on a message read from a dead-letter topic is logged and its offset committed; it is not written to another dead-letter topic. When dead-lettering is enabled, the offset is committed only after the dead-letter write is confirmed; if it is not, the message is delivered again.

## Ordering and duplicates

- Delivery is at least once. A message can arrive more than once, after a redelivery or a retry.
- Output events get a deterministic `envelope_id`, `uuid5(correlation_id, "<event class name>:<index>")`, so a redelivered input produces the same output ids and a consumer can drop repeats by id.
- Order holds only within a partition. The runtime keys each output event by the first of `entity_id`, `node_id`, `session_id` or `correlation_id` found on the payload, so events about one entity land on the same partition in order. An event with none of these fields has no key and no ordering guarantee.
- An envelope the runtime publishes in response to a consumed message carries that message's `correlation_id` and a `parent_envelope_id`, the id of the consumed envelope.

## Testing

A canonical handler can be tested without a bus: build the request model, call `handle`, check the result. For tests that need publishing and subscribing, `EventBusInmemory` implements the same protocols as the Kafka bus.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Envelope Flow Architecture](onex-envelope-flow-architecture.md)
- [Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Event Envelope Canonical Field Names](../reference/event-envelope-field-names.md)
- [ONEX topic taxonomy](../reference/onex-topic-taxonomy.md)
- [ONEX Terminology](../reference/onex-terminology.md): definitions of event, intent, projection and the archetypes
