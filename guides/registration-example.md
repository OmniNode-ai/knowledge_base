---
type: guide
status: current
date: "2026-07-21"
title: "2-Way Registration: A Complete ONEX Example"
topics: [omnibase-infra, registration, example]
refs: []
---


# 2-Way Registration: A Complete ONEX Example

Node registration in `omnibase_infra` is a small, real workflow that uses most of the ONEX
building blocks: a node that publishes events, a contract-driven orchestrator, handlers that
do I/O, a pure decision function, intents that describe database writes, and a runtime that
carries them out. This guide follows one node through it, in the order the messages flow,
and points at the code to read at each step. The reference description, with every state
and topic, is [the registration workflow page](../architecture/registration-workflow.md).

"2-way" is the name the code uses for this pattern; the end-to-end test module is
`test_two_way_registration_e2e.py`. The node talks to the platform (an introspection event,
then heartbeats), and the platform talks back (registration events, and requests for nodes
to introspect again). PostgreSQL is the only registration store.

All paths below are in the `omnibase_infra` repository, under `src/omnibase_infra/` unless
they start with `tests/`.

## The flow at a glance

```text
node process                    event bus                     registration orchestrator
------------                    ---------                     -------------------------
publish_introspection()  --->  onex.evt.platform.        --->  HandlerNodeIntrospected
                               node-introspection.v1             reads projection row
                                                                 RegistrationReducerService
                                                                   .decide_introspection()
                                                                 -> 2 events + 1 intent
                               onex.evt.platform.        <---  runtime publishes events
                               node-registration-initiated.v1
                               onex.evt.platform.
                               node-became-active.v1
                                                               runtime runs the intent:
                                                               upsert row as ACTIVE
                                                               in PostgreSQL

heartbeat loop (30 s)    --->  onex.evt.platform.        --->  HandlerNodeHeartbeat
                               node-heartbeat.v1                 extends liveness deadline

                               onex.intent.platform.     --->  HandlerRuntimeTick
                               runtime-tick.v1                   finds overdue nodes
                               onex.evt.platform.        <---    -> liveness-expired events
                               node-liveness-expired.v1
```

## Step 1: the node announces itself

Read `mixins/mixin_node_introspection.py`. A node mixes in `MixinNodeIntrospection`, calls
`initialize_introspection()` with a `ModelIntrospectionConfig`, and on startup calls:

```python
await self.publish_introspection(reason="startup")
await self.start_introspection_tasks(
    enable_heartbeat=True,
    heartbeat_interval_seconds=30.0,
    enable_registry_listener=True,
)
```

The config's default topics are `onex.evt.platform.node-introspection.v1` for the
announcement, `onex.evt.platform.node-heartbeat.v1` for heartbeats, and
`onex.cmd.platform.request-introspection.v1` for the requests the registry listener answers.
The default heartbeat interval, 30 seconds, comes from
`models/runtime_timeouts/runtime_timeouts.yaml`.

## Step 2: the contract routes the event to a handler

Read `nodes/node_registration_orchestrator/contract.yaml`. The node class in `node.py`
extends `NodeOrchestrator` from `omnibase_core` and adds no behaviour (its `__init__` only
calls the base class); behaviour comes from the contract. Its `event_bus.subscribe_topics` block lists the topics, and `handler_routing`
maps each message type to a handler:

```yaml
handler_routing:
  routing_strategy: "payload_type_match"
  handlers:
    - event_model:
        name: "ModelNodeIntrospectionEvent"
        module: "omnibase_infra.models.registration.model_node_introspection_event"
      event_type: "platform.node-introspection"
      handler:
        name: "HandlerNodeIntrospected"
        module: "omnibase_infra.nodes.node_registration_orchestrator.handlers.handler_node_introspected"
```

The same block routes runtime ticks, acknowledgement commands, heartbeats and two topic
catalog commands to their own handlers in `handlers/`.

## Step 3: the handler reads state and asks for a decision

Read `handlers/handler_node_introspected.py`. Every registration handler takes a
`ModelInjectedRequest`, which carries the message, the runtime's clock reading and the
correlation id, and returns a `ModelHandlerOutput`:

```python
async def handle(
    self,
    request: ModelInjectedRequest[ModelNodeIntrospectionEvent],
) -> ModelHandlerOutput[object]:
```

The handler reads the node's row from the `registration_projections` table through
`ProjectionReaderRegistration.get_entity_state()`, then calls
`RegistrationReducerService.decide_introspection()` with that row, the event, the correlation
id and `request.now`. The decision takes the time from the request and never reads the
system clock.

## Step 4: a pure function decides

Read `nodes/node_registration_orchestrator/services/registration_reducer_service.py`. It
performs no I/O. For a node with no row, or one in `LIVENESS_EXPIRED`, `REJECTED`,
`ACK_TIMED_OUT` or `AWAITING_ACK`, `decide_introspection()` returns a decision with:

- `new_state=EnumRegistrationState.ACTIVE`;
- `events=(ModelNodeRegistrationInitiated, ModelNodeBecameActive)`;
- `intents=(upsert_intent,)`, where the intent is built like this:

```python
upsert_intent = ModelIntent(
    intent_type=postgres_payload.intent_type,
    target=load_intent_target_uris().target(
        load_intent_target_uris().node_registrations, node_id
    ),
    payload=postgres_payload,
)
```

`postgres_payload` is a `ModelPayloadPostgresUpsertRegistration`, intent type
`postgres.upsert_registration`. The target URI's base, `postgres://node_registrations`, comes
from `models/intent_target_uris/intent_target_uris.yaml`. For a node that is already
`ACTIVE`, or in `PENDING_REGISTRATION`, `ACCEPTED` or `ACK_RECEIVED`, the decision is a
no-op.

The node goes straight to `ACTIVE`; nothing waits for an acknowledgement.

## Step 5: the runtime publishes the events and runs the intent

The handler returns the decision's events and intents. The runtime publishes the events, and
the orchestrator plugin (`nodes/node_registration_orchestrator/plugin.py`) supplies the
executors: at startup it reads the contract's `intent_routing_table` and registers
`IntentEffectPostgresUpsert` for `postgres.upsert_registration` and
`IntentEffectPostgresUpdate` for `postgres.update_registration`. The upsert writes the row
with state `active` and a liveness deadline `ONEX_LIVENESS_INTERVAL_SECONDS` (default 60)
after the registration time.

## Step 6: heartbeats and expiry

Read `handlers/handler_node_heartbeat.py` and `handlers/handler_runtime_tick.py`. Each
heartbeat produces one `postgres.update_registration` intent that moves the node's liveness
deadline to the heartbeat time plus 90 seconds (`liveness_window_seconds`). Heartbeats for a
node in a terminal state are ignored.

The orchestrator does not watch the clock. On each runtime tick it looks for `ACTIVE` rows
whose liveness deadline has passed and emits `ModelNodeLivenessExpired` for each. When the
runtime wiring has both an event bus and a projector the work is done by
`TimeoutCoordinator`, whose emitter then sets the row to `LIVENESS_EXPIRED` so the node is
not reported twice; otherwise the handler calls `decide_timeout()` itself. The
[workflow page](../architecture/registration-workflow.md) has the detail. A node that
expired and starts again simply introspects again and is registered afresh.

## Running the flow yourself

The end-to-end tests in `tests/integration/registration/e2e/` run this flow against a real
broker and database: `test_two_way_registration_e2e.py` (introspection, registration,
re-introspection requests, heartbeats, recovery, several nodes, graceful degradation,
the registry registering itself), `test_full_orchestrator_flow.py`, `test_runtime_e2e.py`
and `test_topic_catalog_e2e.py`. They need `KAFKA_BOOTSTRAP_SERVERS` and
`KAFKA_INTEGRATION_TESTS=1` for the broker, and `OMNIBASE_INFRA_DB_URL` (or the
`POSTGRES_*` variables) for PostgreSQL. From an `omnibase_infra` checkout with those set:

```bash
uv run pytest tests/integration/registration/e2e/ -v
```

## What this example shows

- **Contract-driven nodes.** The orchestrator class has no methods of its own; topics,
  handler routing and intent routing are all in `contract.yaml`.
- **Handlers own I/O, decisions are pure.** Handlers read the projection and return output;
  `RegistrationReducerService` decides with no I/O, so it can be tested without
  infrastructure.
- **Intents instead of direct writes.** A decision describes the database change as a typed
  `ModelIntent`; the runtime picks the executor from the intent type.
- **Injected time.** Handlers take `now` from the request, and timeouts are evaluated on
  runtime ticks rather than on timers inside the orchestrator.
- **Idempotency.** A repeated introspection for an active node is a no-op.

## Related Documentation

- [Registration workflow](../architecture/registration-workflow.md) — states, topics, settings and current limits
- [Node registration orchestrator reference](../reference/omnibase-infra-node-registration-orchestrator.md)
- [The four node archetypes](../architecture/onex-four-node-architecture.md)
- [Message dispatch engine](../architecture/message-dispatch-engine.md)
- [Quick start](omnibase-core-quick-start.md)
