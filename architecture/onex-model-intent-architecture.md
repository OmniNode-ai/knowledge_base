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

1. **Core intents**, in `omnibase_core.models.intents`. A closed set of typed classes (for example `ModelPersistStateIntent` and `ModelPostgresUpsertRegistrationIntent`, both built on `ModelCoreIntent`) used as a discriminated union, so a consumer can match on every variant exhaustively.
2. **Extension intents**, the generic `ModelIntent` this page describes, in `omnibase_core/models/reducer/model_intent.py`. It is the open-ended form for plugins and for intent kinds not known when the platform was built: routing is by a string `intent_type` and the payload is any object that satisfies a protocol.

The orchestrator-side counterpart, a command sent to another node, is [ModelAction](onex-model-action-architecture.md). For `lease_id` and `epoch` on an intent, see [Lease Management Pattern](onex-lease-management-pattern.md).

## How it works

1. **A reducer builds the intent.**

   ```python
   from omnibase_core.models.reducer import ModelIntent
   ```

   `ProtocolIntentPayload` requires one thing, a string `intent_type`. The payloads shipped in `omnibase_core.models.reducer.payloads` all extend `ModelIntentPayloadBase` and pin `intent_type` to a fixed literal, for example `ModelPayloadLogEvent` (`log_event`), `ModelPayloadMetric` (`record_metric`) and `ModelPayloadExtension` (`extension`), the catch-all for plugins. A plugin can also define its own payload class with its own `intent_type` literal.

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

2. **The reducer returns it.** A reducer returns its intents in `ModelReducerOutput.intents` (`omnibase_core.models.reducer.model_reducer_output`), a `tuple[ModelIntent, ...]` that defaults to empty.
3. **The runtime executes it.** Execution is done by the runtime in `omnibase_infra`, not by a method on an effect node. The runtime's `DispatchResultApplier` (`omnibase_infra/runtime/service_dispatch_result_applier.py`) passes the intents to the `IntentExecutor` (`omnibase_infra/runtime/service_intent_executor.py`).
4. **The executor routes it.** The executor reads the routing key from **`payload.intent_type`**. It never falls back to the outer `ModelIntent.intent_type`; a payload without an `intent_type` raises a `RuntimeHostError`. It looks the key up in its table of effect handlers. An intent type with no registered handler raises a `RuntimeHostError` rather than being dropped. Runtime intent types use a short `{service}.{operation}` form such as `postgres.upsert_registration` or `ledger.append`.
5. **An effect handler does the I/O.** The handler is called as `await handler.execute(payload, correlation_id=...)`. Effect handlers satisfy `ProtocolIntentEffect`: `async def execute(self, payload: object, *, correlation_id: UUID | None = None) -> None`. The adapters shipped in `omnibase_infra/runtime/intent_effects/` include `IntentEffectPostgresUpsert`, `IntentEffectPostgresUpdate` and `IntentEffectDispatchBridge`.

## Where it lives

- `omnibase_core`: `ModelIntent` in `omnibase_core/models/reducer/model_intent.py`, its payloads in `omnibase_core.models.reducer.payloads`.
- `omnibase_infra`: the `IntentExecutor` in `omnibase_infra/runtime/service_intent_executor.py` and the effect adapters in `omnibase_infra/runtime/intent_effects/`.

## Current limits

- **omnibase_infra: order, not priority.** `IntentExecutor.execute_all` runs a batch's intents one after another in the order given and does not sort by `priority`.
- **omnibase_core and omnibase_infra: the payload's routing key wins.** Set `intent_type` on the `ModelIntent` to the same value as the payload's, or expect a warning; the payload's value is the one that routes.
