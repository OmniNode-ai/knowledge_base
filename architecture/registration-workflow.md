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

This page describes the workflow as it runs in `omnibase_infra`. Every path below is under
`src/omnibase_infra/` in that repository.

## Participants

| Component | Where it lives | What it does |
|---|---|---|
| `MixinNodeIntrospection` | `mixins/mixin_node_introspection.py` | Mixed into a node; publishes its introspection event and its heartbeats. |
| `NodeRegistrationOrchestrator` | `nodes/node_registration_orchestrator/` | `ORCHESTRATOR_GENERIC` node. Subscribes to the registration topics and routes each message to a handler declared in its `contract.yaml`. The class in `node.py` extends `NodeOrchestrator` from `omnibase_core` and adds no behaviour of its own (its `__init__` only calls the base class). |
| `RegistrationReducerService` | `nodes/node_registration_orchestrator/services/registration_reducer_service.py` | Pure decision functions: given the node's current projection row and an incoming message, return the events to publish and the database intents to run. No I/O. |
| `registration_projections` | PostgreSQL table, read by `projectors/projection_reader_registration.py` | One row per node: its current state, deadlines and capabilities. |
| `NodeRegistryEffect` | `nodes/node_registry_effect/` | `EFFECT_GENERIC` node for registration records in PostgreSQL (see [The registry effect node](#the-registry-effect-node)). |
| `NodeRegistrationReducer` | `nodes/node_registration_reducer/` | Contract-driven `REDUCER_GENERIC` node with its own small state machine (see [The registration reducer node](#the-registration-reducer-node)). |

Handlers do the I/O (read the projection row, hand work to the runtime) and delegate every
decision to `RegistrationReducerService`. That split keeps the decision logic testable
without a database or a broker.

## 1. A node announces itself

A node class uses the mixin, initialises it with a `ModelIntrospectionConfig`
(`models/discovery/model_introspection_config.py`) and publishes on startup. This is the
usage shown in the mixin's own docstring:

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
loop; its default interval is `introspection_heartbeat_interval_seconds` from
`models/runtime_timeouts/runtime_timeouts.yaml`, which is 30 seconds.

## 2. The orchestrator decides

The orchestrator's `HandlerNodeIntrospected`
(`nodes/node_registration_orchestrator/handlers/handler_node_introspected.py`) receives the
event wrapped in a `ModelInjectedRequest`, which carries the event, the runtime's clock
reading (`now`) and the correlation id:

```python
async def handle(
    self,
    request: ModelInjectedRequest[ModelNodeIntrospectionEvent],
) -> ModelHandlerOutput[object]:
```

It records the topics the node says it publishes (for the topic catalog), reads the node's
row from the projection, and calls `RegistrationReducerService.decide_introspection()`.

The decision depends only on the node's current state:

| Current state | Decision |
|---|---|
| no row (new node) | register |
| `LIVENESS_EXPIRED`, `REJECTED`, `ACK_TIMED_OUT`, `AWAITING_ACK` | register again |
| `PENDING_REGISTRATION`, `ACCEPTED`, `ACK_RECEIVED`, `ACTIVE` | no-op |

To register, the service returns a frozen `ModelReducerDecision` with:

- `new_state = ACTIVE` and `reason = "Registration initiated (direct-to-active)"`;
- two events, `ModelNodeRegistrationInitiated` and `ModelNodeBecameActive`;
- one intent, a `ModelIntent` whose payload is a `ModelPayloadPostgresUpsertRegistration`
  (intent type `postgres.upsert_registration`) and whose target is
  `postgres://node_registrations/<node_id>`, built from
  `models/intent_target_uris/intent_target_uris.yaml`.

The upserted row has `current_state` `active`, `registered_at`, `updated_at` and
`last_heartbeat_at` set to `now`, a `liveness_deadline` of `now + liveness_interval_seconds`,
and both timeout markers cleared, so a node that expired and comes back can expire again.

There is no acknowledgement round trip on this path: the node is `ACTIVE` as soon as the
upsert is applied.

## 3. The runtime applies the decision

The handler returns the events and intents in a `ModelHandlerOutput`; it does not publish
the events or write the projection row itself. The runtime publishes the events and runs the
intents. The orchestrator's contract lists both registration intent types in its
`intent_consumption` block:

```yaml
intent_consumption:
  subscribed_intents:
    - "postgres.upsert_registration"
    - "postgres.update_registration"
  intent_routing_table:
    "postgres.upsert_registration": "node_registry_effect"
    "postgres.update_registration": "node_registry_effect"
```

When the orchestrator's runtime plugin (`nodes/node_registration_orchestrator/plugin.py`)
starts, it reads that table and registers an executor for each intent type whose resources
are available: `IntentEffectPostgresUpsert` (needs the projector) and
`IntentEffectPostgresUpdate` (needs the database pool), both from
`omnibase_infra.runtime.intent_effects`. The plugin keys the executors on the intent type; the
node name on the right of the table is not used to look up an executor, so these two adapters
do the writes, not `NodeRegistryEffect`. An intent type with no executor registered is
logged as a startup warning.

## 4. Heartbeats keep the node alive

Heartbeats arrive on `onex.evt.platform.node-heartbeat.v1` and go to
`HandlerNodeHeartbeat`, which calls `decide_heartbeat()`:

- no row: no-op (the handler logs a warning);
- a terminal state (`LIVENESS_EXPIRED` or `REJECTED`): no-op, the heartbeat is ignored;
- otherwise: one `postgres.update_registration` intent that sets `last_heartbeat_at` and
  moves `liveness_deadline` to the heartbeat timestamp plus `liveness_window_seconds`. No
  event is published. A heartbeat for a node that is not `ACTIVE` is still applied, with a
  warning.

## 5. Timeouts are evaluated on runtime ticks

The orchestrator does not read the wall clock to find overdue nodes: it uses the time the
tick carries. The runtime publishes a tick on `onex.intent.platform.runtime-tick.v1`, and
`HandlerRuntimeTick` finds the rows whose deadline has passed:

- an ack deadline has passed for a row in `ACCEPTED` or `AWAITING_ACK` that has no
  `ack_timeout_emitted_at` marker;
- a liveness deadline has passed for a row in `ACTIVE`.

When the runtime wiring has both an event bus and a projector, the handler hands the tick to
a `TimeoutCoordinator` (a scanner and an emitter, in `omnibase_infra.services`). The emitter
publishes `ModelNodeRegistrationAckTimedOut` or `ModelNodeLivenessExpired` and then updates
the row: for an ack timeout it stamps `ack_timeout_emitted_at`; for liveness expiry it sets
`current_state` to `LIVENESS_EXPIRED` and stamps `liveness_timeout_emitted_at`. Without an
event bus or without a projector, the handler falls back to calling `decide_timeout()`
itself, which returns the same two event types and no intents, and publishes snapshot
tombstones for expired nodes when a snapshot publisher is configured.

Because introspection now goes straight to `ACTIVE`, liveness expiry is the timeout that
matters in practice; the ack timeout only applies to rows an older runtime left in
`ACCEPTED` or `AWAITING_ACK`.

## 6. The acknowledgement command

`onex.cmd.platform.node-registration-acked.v1` (`ModelNodeRegistrationAcked`) is still
handled, by `HandlerNodeRegistrationAcked` and `decide_ack()`:

| Current state | Decision |
|---|---|
| `ACCEPTED`, `AWAITING_ACK` | publish `ModelNodeRegistrationAckReceived` and `ModelNodeBecameActive`, update the row to `ACTIVE` |
| `ACK_RECEIVED`, `ACTIVE` | no-op (duplicate) |
| `PENDING_REGISTRATION` | no-op (too early) |
| `ACK_TIMED_OUT` | no-op (too late) |
| no row, or a terminal state | no-op |

When it activates a node, the ack handler also publishes an `ACTIVE` snapshot through the
snapshot publisher, if one is configured (see [Snapshot Publishing](snapshot-publishing.md)).

## Registration states

`EnumRegistrationState` (`enums/enum_registration_state.py`) defines eight states:
`PENDING_REGISTRATION`, `ACCEPTED`, `AWAITING_ACK`, `REJECTED`, `ACK_TIMED_OUT`,
`ACK_RECEIVED`, `ACTIVE` and `LIVENESS_EXPIRED`. `REJECTED` and `LIVENESS_EXPIRED` are
terminal (`is_terminal()`). A new registration writes only `ACTIVE`. `ACCEPTED`,
`AWAITING_ACK` and `ACK_RECEIVED` belong to the acknowledgement flow, and the remaining
states to rejection and timeouts.

## Topics

The orchestrator subscribes to six topics, each routed to one handler by the
`handler_routing` block of its contract:

| Topic | Message | Handler |
|---|---|---|
| `onex.evt.platform.node-introspection.v1` | `ModelNodeIntrospectionEvent` | `HandlerNodeIntrospected` |
| `onex.intent.platform.runtime-tick.v1` | `ModelRuntimeTick` | `HandlerRuntimeTick` |
| `onex.cmd.platform.node-registration-acked.v1` | `ModelNodeRegistrationAcked` | `HandlerNodeRegistrationAcked` |
| `onex.evt.platform.node-heartbeat.v1` | `ModelNodeHeartbeatEvent` | `HandlerNodeHeartbeat` |
| `onex.cmd.platform.topic-catalog-query.v1` | `ModelTopicCatalogQuery` | `HandlerTopicCatalogQuery` |
| `onex.cmd.platform.request-introspection.v1` | `ModelTopicCatalogRequest` | `HandlerCatalogRequest` |

The registration events it publishes include
`onex.evt.platform.node-registration-initiated.v1`, `onex.evt.platform.node-became-active.v1`,
`onex.evt.platform.node-registration-ack-received.v1`,
`onex.evt.platform.node-registration-ack-timed-out.v1`,
`onex.evt.platform.node-liveness-expired.v1` and
`onex.evt.platform.registration-snapshots.v1`. The full list is the `publish_topics` block
of `nodes/node_registration_orchestrator/contract.yaml`.

## Settings

The orchestrator reads two switches, declared in the `descriptor` block of its contract and
resolved by `ModelRegistrationSettings` (`models/registration/model_registration_settings.py`):

| Variable | Default | Effect |
|---|---|---|
| `ONEX_LIVENESS_INTERVAL_SECONDS` | `60` | Offset of a newly registered node's liveness deadline. |
| `ONEX_REGISTRATION_AUTO_ACK` | `false` | For local and development use: publish the ack command on the node's behalf after a registration (see [Current limits](#current-limits)). |

`RegistrationReducerService` itself takes the timing values in its constructor:

```python
def __init__(
    self,
    liveness_interval_seconds: int = 60,
    liveness_window_seconds: float = 90.0,
) -> None:
```

## The registry effect node

`NodeRegistryEffect` takes a `ModelRegistryRequest` and returns a `ModelRegistryResponse`.
The registration flow on this page writes through the intent adapters described in
[section 3](#3-the-runtime-applies-the-decision), not through this node. Its contract routes
three operations to PostgreSQL handlers in `nodes/node_registry_effect/handlers/`:

| Operation | Handler |
|---|---|
| `register_node` | `HandlerPostgresUpsert` |
| `deregister_node` | `HandlerPostgresDeactivate` |
| `retry_partial_failure` | `HandlerPartialRetry` (backend chosen by the request's `target_backend`) |

The contract configures a circuit breaker for the `postgres` backend that opens after 5
failures and resets after 60 seconds.

## The registration reducer node

`NodeRegistrationReducer` is a declarative reducer whose `contract.yaml` defines a state
machine with four states: `idle`, `pending`, `complete` and `failed`. An
`introspection_received` trigger moves `idle` to `pending` and emits a
`postgres.upsert_registration` intent; `postgres_confirmed` moves `pending` to `complete`;
`error_received` moves `pending` to `failed`; `validation_failed` moves `idle` to `failed`;
`reset` returns `complete` or `failed` to `idle`. The pure logic is the `RegistrationReducer`
class in `registration_reducer.py`. The orchestrator handlers described above do not call it;
their decisions come from `RegistrationReducerService`.

## Tests

The end-to-end tests are in `tests/integration/registration/e2e/` in `omnibase_infra`:
`test_two_way_registration_e2e.py`, `test_full_orchestrator_flow.py`, `test_runtime_e2e.py`
and `test_topic_catalog_e2e.py`. They run against a real Kafka-compatible broker and
PostgreSQL, configured with `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_INTEGRATION_TESTS=1` and
either `OMNIBASE_INFRA_DB_URL` or the `POSTGRES_*` variables.

## Current limits

- **The contract text lags the code in places.** The orchestrator contract's
  `state_decision_matrix` still lists `AWAITING_ACK` as a no-op, and some of its
  descriptions still mention Consul. What runs is `RegistrationReducerService`, which
  re-registers a node in `AWAITING_ACK` and writes to PostgreSQL only.
- **The auto-ack switch does not fire on the introspection path.** The introspection
  dispatcher publishes the ack command only when the handler's output contains a
  `ModelNodeRegistrationAccepted` event, and `decide_introspection()` does not emit one, so
  setting `ONEX_REGISTRATION_AUTO_ACK` to `true` does not publish an ack there.
- **No snapshot on first registration.** The introspection handler publishes no snapshot;
  the ack handler publishes an `ACTIVE` snapshot when it activates a node.

## Related Documentation

- [2-Way Registration: A Complete ONEX Example](../guides/registration-example.md) — the same flow, followed step by step
- [Node registration orchestrator reference](../reference/omnibase-infra-node-registration-orchestrator.md)
- [Architecture Overview](onex-runtime-overview.md) — High-level system architecture
- [Message dispatch engine](message-dispatch-engine.md) — how handlers are wired to topics
- [Snapshot Publishing](snapshot-publishing.md) — Snapshot publication patterns
- [Event Bus Integration Guide](event-bus-integration.md) — Kafka event streaming
- [Circuit breaker pattern](onex-circuit-breaker-pattern.md)
