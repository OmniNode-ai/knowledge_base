---
type: architecture
status: accepted
date: "2026-07-21"
title: "REGISTRATION WORKFLOW"
topics: [omnibase-infra, registration, workflow]
refs: []
---


# REGISTRATION WORKFLOW

Registration is how the platform learns that a node process exists and is alive. A node
announces itself on the event bus; the registration orchestrator in `omnibase_infra` decides
what that announcement means, records the node in PostgreSQL as `ACTIVE`, and from then on
keeps it alive only as long as heartbeats keep arriving. PostgreSQL is the only registration
backend.

The [registration example](../guides/registration-example.md) follows the same flow step by
step, with the file to read at each step.

## How it works

Every path below is under `src/omnibase_infra/` in the `omnibase_infra` repository.

### 1. A node announces itself

A node class mixes in `MixinNodeIntrospection`, initialises it with a
`ModelIntrospectionConfig` and publishes on startup. This is the usage shown in the mixin's
own docstring:

```python
from omnibase_core.enums import EnumNodeKind
from omnibase_infra.mixins import MixinNodeIntrospection
from omnibase_infra.models.discovery import ModelIntrospectionConfig

class MyNode(MixinNodeIntrospection):
    def __init__(self, node_config, event_bus=None):
        config = ModelIntrospectionConfig(
            node_id=node_config.node_id,
            node_type=EnumNodeKind.EFFECT,
            node_name="my_node",
            event_bus=event_bus,
        )
        self.initialize_introspection(config)

    async def startup(self):
        await self.publish_introspection(reason="startup")
        await self.start_introspection_tasks(
            enable_heartbeat=True,
            heartbeat_interval_seconds=30.0,
            enable_registry_listener=True,
        )
```

`publish_introspection()` sends a `ModelNodeIntrospectionEvent` to
`onex.evt.platform.node-introspection.v1`. If the event bus is unavailable it logs a warning
and returns `False` instead of raising. `start_introspection_tasks()` starts the heartbeat
loop; its default interval is 30 seconds.

### 2. The orchestrator decides

The orchestrator routes each message to a handler declared in its `contract.yaml`. The
introspection event goes to `HandlerNodeIntrospected`, wrapped in a `ModelInjectedRequest`
that carries the event, the runtime's clock reading (`now`) and the correlation id. The
handler reads the node's row from the `registration_projections` table and calls
`RegistrationReducerService.decide_introspection()`. Handlers do the I/O; the service makes
the decision and does no I/O itself.

For a node with no row, or one in `LIVENESS_EXPIRED`, `REJECTED`, `ACK_TIMED_OUT` or
`AWAITING_ACK`, the decision is to register: the new state is `ACTIVE`, with two events
(`ModelNodeRegistrationInitiated` and `ModelNodeBecameActive`) and one
`postgres.upsert_registration` intent. For a node already `ACTIVE`, or in
`PENDING_REGISTRATION`, `ACCEPTED` or `ACK_RECEIVED`, it is a no-op. There is no
acknowledgement round trip on this path: the node is `ACTIVE` as soon as the upsert is
applied.

### 3. The runtime applies the decision

The handler returns the events and intents in a `ModelHandlerOutput`; it does not publish
the events or write the projection row itself. When the orchestrator's runtime plugin
(`nodes/node_registration_orchestrator/plugin.py`) starts, it reads the
`intent_routing_table` in the contract and registers an executor for each intent type whose
resources are available: `IntentEffectPostgresUpsert` (needs the projector) and
`IntentEffectPostgresUpdate` (needs the database pool), both from
`omnibase_infra.runtime.intent_effects`. An intent type with no executor registered is
logged as a startup warning.

The upserted row has `current_state` `active` and a liveness deadline of `now` plus
`ONEX_LIVENESS_INTERVAL_SECONDS` (default 60).

### 4. Heartbeats keep the node alive

Heartbeats arrive on `onex.evt.platform.node-heartbeat.v1` and go to
`HandlerNodeHeartbeat`, which calls `decide_heartbeat()`. A heartbeat for a node in a
terminal state (`LIVENESS_EXPIRED` or `REJECTED`) is ignored. Otherwise it produces one
`postgres.update_registration` intent that sets `last_heartbeat_at` and moves the liveness
deadline to the heartbeat timestamp plus 90 seconds (`liveness_window_seconds`). No event
is published.

### 5. Expiry is evaluated on runtime ticks

The orchestrator routes `ModelRuntimeTick` messages from
`onex.intent.platform.runtime-tick.v1` to `HandlerRuntimeTick`, which finds nodes whose
liveness deadline has passed; their expiry is published on
`onex.evt.platform.node-liveness-expired.v1`. A node in `LIVENESS_EXPIRED` that introspects
again is registered again, as in step 2.

The acknowledgement command, `onex.cmd.platform.node-registration-acked.v1`, is still
handled, by `HandlerNodeRegistrationAcked` and `decide_ack()`, but a new registration does
not wait for it.

## Where it lives

In the `omnibase_infra` repository, under `src/omnibase_infra/`:

- `nodes/node_registration_orchestrator/`: the orchestrator, with its `contract.yaml` (topics
  and handler routing), its handlers, and the decisions in
  `services/registration_reducer_service.py`.
- `mixins/mixin_node_introspection.py`: the mixin a node uses to announce itself and send
  heartbeats.

The end-to-end tests are in `tests/integration/registration/e2e/`.

## Current limits

- In `omnibase_infra`, the orchestrator contract's `state_decision_matrix` still lists
  `AWAITING_ACK` as a no-op and some of its descriptions still mention Consul, while
  `RegistrationReducerService` re-registers a node in `AWAITING_ACK` and writes to
  PostgreSQL only.
- In `omnibase_infra`, the orchestrator handlers do not call the `RegistrationReducer` class
  of the separate `nodes/node_registration_reducer/` node; their decisions come from
  `RegistrationReducerService`.
- In `omnibase_infra`, the registration end-to-end tests need a real Kafka-compatible broker
  and PostgreSQL (`KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_INTEGRATION_TESTS=1`, and
  `OMNIBASE_INFRA_DB_URL` or the `POSTGRES_*` variables).

## Related Documentation

- [2-Way Registration: A Complete ONEX Example](../guides/registration-example.md) — the same flow, followed step by step
- [Node registration orchestrator reference](../reference/omnibase-infra-node-registration-orchestrator.md)
- [Architecture Overview](onex-runtime-overview.md) — High-level system architecture
- [Message dispatch engine](message-dispatch-engine.md) — how handlers are wired to topics
- [Snapshot Publishing](snapshot-publishing.md) — Snapshot publication patterns
- [Event Bus Integration Guide](event-bus-integration.md) — Kafka event streaming
- [Circuit breaker pattern](onex-circuit-breaker-pattern.md)
