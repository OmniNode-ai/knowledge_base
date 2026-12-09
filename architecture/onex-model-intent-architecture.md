---
type: architecture
status: accepted
date: "2026-09-02"
title: "ModelIntent Architecture"
topics:
  - omnibase-core
  - model
  - intent
  - architecture
refs: []
---

# ModelIntent Architecture

> **See Also**: [ONEX Terminology](../reference/onex-terminology.md) for canonical definitions. This document expands on the **Intent** concept from the terminology reference.

## What an intent is

An intent is a side effect written down as data instead of performed. A reducer in ONEX is meant to be a pure function of its input,

```text
delta(state, action) -> (new_state, intents[])
```

so when a state change should also cause a log line, a metric, a database write or a notification, the reducer does not do it. It returns an intent object describing it, and the runtime hands that intent to an effect handler that does the I/O. This keeps the state transition testable and replayable on its own, and puts every side effect in one visible place.

`omnibase_core` has two kinds of intent:

1. **Core intents**, in `omnibase_core.models.intents`. A closed set of typed classes (for example `ModelPersistStateIntent` and `ModelPostgresUpsertRegistrationIntent`, both built on `ModelCoreIntent`) used as a discriminated union, so a consumer can match on every variant exhaustively. They cover registration, persistence and lifecycle work inside the platform.
2. **Extension intents**, the generic `ModelIntent` this page describes, in `omnibase_core/models/reducer/model_intent.py`. It is the open-ended form for plugins and for intent kinds not known when the platform was built: routing is by a string `intent_type` and the payload is any object that satisfies a protocol.

The orchestrator-side counterpart, a command sent to another node, is [ModelAction](onex-model-action-architecture.md).

## The ModelIntent model

```python
from omnibase_core.models.reducer import ModelIntent
```

| Field | Type | Required | Default and limits |
|---|---|---|---|
| `intent_id` | `UUID` | no | new `uuid4()` |
| `intent_type` | `str` | yes | 1 to 100 characters, for example `"log_event"` |
| `target` | `str` | yes | 1 to 200 characters; the service, channel or topic meant to act on it |
| `payload` | `ProtocolIntentPayload` | yes | a typed payload object, never a dict |
| `priority` | `int` | no | 1, range 1 to 10, higher is more urgent |
| `lease_id` | `UUID \| None` | no | `None` |
| `epoch` | `int \| None` | no | `None`, must be 0 or more when set |

The model is frozen and rejects unknown fields (`frozen=True`, `extra="forbid"`), so an intent cannot be edited after it is built and its payload cannot be read or changed like a dictionary. Two checks warn but do not refuse:

- if `intent_type` differs from `payload.intent_type`, a warning is logged, because the payload's value is the one used for routing (see below);
- if `epoch` is set without `lease_id`, a `UserWarning` is raised. Nothing else reads these two fields.

## Typed payloads

`ProtocolIntentPayload` requires one thing, a string `intent_type`. The payloads shipped in `omnibase_core.models.reducer.payloads` all extend `ModelIntentPayloadBase` and pin `intent_type` to a fixed literal:

| Payload class | `intent_type` | Main fields |
|---|---|---|
| `ModelPayloadLogEvent` | `log_event` | `level` (`DEBUG`, `INFO`, `WARNING`, `ERROR`), `message`, `context` |
| `ModelPayloadMetric` | `record_metric` | `name`, `value`, `metric_type` (`counter`, `gauge`, `histogram`, `summary`), `labels`, `unit` |
| `ModelPayloadWrite` | `write` | `path`, `content`, `content_type`, `encoding`, `create_dirs`, `overwrite`, `metadata` |
| `ModelPayloadNotify` | `notify` | `channel` (`email`, `sms`, `slack`, `pagerduty`, `webhook`, `teams`), `recipients`, `subject`, `body`, `priority` (`low` to `critical`) |
| `ModelPayloadEmitEvent` | `emit_event` | an event to publish |
| `ModelPayloadHTTP` | `http_request` | an HTTP call |
| `ModelPayloadPersistState`, `ModelPayloadPersistResult` | `persist_state`, `persist_result` | state or result to store |
| `ModelPayloadFSMStateAction`, `ModelPayloadFSMTransitionAction`, `ModelPayloadFSMCompleted` | `fsm_state_action`, `fsm_transition_action`, `fsm_completed` | FSM bookkeeping |
| `ModelPayloadProjectionIntent` | `projection_intent` | a projection update |
| `ModelPayloadExtension` | `extension` | `extension_type`, `plugin_name`, `version`, `data`, `config`, `timeout_seconds`; the catch-all for plugins |

A plugin can also define its own payload class with its own `intent_type` literal.

This is how `NodeReducer` itself builds an intent (from `omnibase_core/nodes/node_reducer.py`, shortened):

```python
ModelIntent(
    intent_type="log_event",
    target="logging_service",
    payload=ModelPayloadLogEvent(
        level="WARNING",
        message="Ignoring reserved FSM context keys supplied in reducer metadata: ...",
        context={"operation_id": str(input_data.operation_id)},
    ),
    priority=3,
)
```

## How intents leave a reducer

A reducer returns its intents in `ModelReducerOutput.intents` (`omnibase_core.models.reducer.model_reducer_output`), a `tuple[ModelIntent, ...]` that defaults to empty. The output also requires `result`, `operation_id`, `reduction_type`, `processing_time_ms` and `items_processed`.

The shipped reducer, `NodeReducer`, is driven by an FSM declared in the node's YAML contract rather than by hand-written Python, and it fills that tuple itself: warnings like the one above first, then the intents the FSM produced, then projection intents.

## How intents are executed

Execution is done by the runtime in `omnibase_infra`, not by a method on an effect node:

1. A node's handler returns a result that carries intents. The runtime's `DispatchResultApplier` (`omnibase_infra/runtime/service_dispatch_result_applier.py`) passes them to the `IntentExecutor` (`omnibase_infra/runtime/service_intent_executor.py`).
2. The executor reads the routing key from **`payload.intent_type`**. It never falls back to the outer `ModelIntent.intent_type`; a payload without an `intent_type` raises a `RuntimeHostError`.
3. It looks the key up in its table of effect handlers. The table comes from the node contract's `intent_consumption.intent_routing_table`, which maps an intent type to the effect that executes it, for example:

   ```yaml
   intent_consumption:
     intent_routing_table:
       "ledger.append": "node_ledger_write_effect"
   ```

   An intent type with no registered handler raises a `RuntimeHostError` rather than being dropped. Runtime intent types use a short `{service}.{operation}` form such as `postgres.upsert_registration` or `ledger.append`.
4. The handler is called as `await handler.execute(payload, correlation_id=...)`. Effect handlers satisfy `ProtocolIntentEffect`: `async def execute(self, payload: object, *, correlation_id: UUID | None = None) -> None`. The adapters shipped in `omnibase_infra/runtime/intent_effects/` include `IntentEffectPostgresUpsert`, `IntentEffectPostgresUpdate` and `IntentEffectDispatchBridge`.

When the wiring loads a contract that declares an audit or projection consumer but has neither a result applier nor a resolvable routing table, it marks that contract's wiring as failed instead of skipping it.

## What you can rely on, and the current limits

- **Order, not priority.** `IntentExecutor.execute_all` runs a batch's intents one after another in the order given, sharing one correlation id. It does not sort by `priority`.
- **No rollback.** If one intent fails, the ones before it stay done and the exception propagates. The caller then does not commit the Kafka offset, so the message is delivered again. Effect handlers must therefore be idempotent.
- **Payload routing key.** Set `intent_type` on the `ModelIntent` to the same value as the payload's, or expect a warning; the payload's value is the one that routes.
- **Leases.** `lease_id` and `epoch` on an intent are optional labels. See [Lease Management Pattern](onex-lease-management-pattern.md).
