---
type: architecture
status: accepted
date: "2026-09-02"
title: "Pure FSM Reducer Pattern"
topics:
  - omnibase-core
  - pure
  - fsm
  - reducer
  - pattern
refs: []
summary: "Defines the Pure FSM Reducer pattern, in which Reducer nodes operate as deterministic, side-effect-free state transformation machines following δ(state, action) → (new_state, intents). Covers requirements, intent emission, benefits, anti-patterns, migration from impure reducers, and testing. For anyone implementing NodeReducer classes."
---

# Pure FSM Reducer Pattern

## What the pattern is

A reducer in ONEX is the node kind that holds state. The pattern it follows is a pure state machine: given the current state and a trigger, it computes the next state and a list of side effects it would like to happen, and it performs none of them itself. `omnibase_core` writes the rule as:

```text
delta(state, trigger) -> (new_state, intents)
```

An **intent** is a typed description of a side effect ("persist this state", "record this metric"). The reducer returns intents; other nodes execute them. Keeping I/O out of the reducer is what makes it deterministic, replayable and testable without a database or a bus.

There are two ways to write a reducer in the public repositories, and they differ in what they return. This page describes both and says which to use.

## Form 1: a reducer handler that returns projections

This is the form the dispatch engine enforces for handlers. A reducer handler takes one typed request, folds it into state, and returns the new state as a **projection** (a read-optimised copy of the state) through `ModelHandlerOutput.for_reducer`. The output model rejects events, intents and a result from a reducer (`src/omnibase_core/models/dispatch/model_handler_output.py`), so side effects are requested by an orchestrator, not by the reducer.

`node_redeploy_fsm_reducer` in `omnimarket` is a complete example. Its transition is a module-level pure function that copies the state rather than changing it:

```python
# src/omnimarket/nodes/node_redeploy_fsm_reducer/handlers/handler_redeploy_fsm.py (excerpt)
def advance(
    state: ModelRedeployState,
    phase_success: bool,
    error_message: str | None = None,
) -> tuple[ModelRedeployState, ModelRedeployPhaseEvent]:
    ...
    to_phase = next_phase(from_phase)
    new_state = state.model_copy(
        update={
            "current_phase": to_phase,
            "consecutive_failures": 0,
            "error_message": None,
            "phases_completed": state.phases_completed + 1,
        }
    )
    ...


class HandlerRedeployFsm:
    async def handle(
        self, request: ModelRedeployAdvanceCommand
    ) -> ModelHandlerOutput[None]:
        new_state, _event = advance(
            request.state,
            phase_success=request.phase_success,
            error_message=request.error_message,
        )
        return ModelHandlerOutput.for_reducer(
            input_envelope_id=uuid4(),
            correlation_id=request.state.correlation_id,
            handler_id=HANDLER_ID,
            projections=(new_state,),
        )
```

The request carries the prior state, so the handler keeps nothing between calls. **Use this form for new reducers.** The [REDUCER Node Template](../guides/onex-reducer-node-template.md) walks through building one.

## Form 2: the contract-driven FSM reducer (`NodeReducer`)

`NodeReducer` (`src/omnibase_core/nodes/node_reducer.py`, exported from `omnibase_core.nodes`) is a node base class that runs a state machine declared in the node's contract, with no transition code in Python. Its docstring calls it the "FSM-driven reducer node". A node using it is normally an empty subclass; `omnibase_infra`'s registration reducer is one:

```python
# src/omnibase_infra/nodes/node_registration_reducer/node.py (excerpt)
from omnibase_core.nodes.node_reducer import NodeReducer


class NodeRegistrationReducer(
    NodeReducer["ModelRegistrationState", "ModelRegistrationState"]
):
    """Registration reducer - FSM state transitions driven by contract.yaml."""
```

### How a call goes through it

1. **Construction.** `NodeReducer.__init__(container: ModelONEXContainer)` reads `self.contract.state_machine` when the node has a contract with that field, and initialises the state machine at its `initial_state`.
2. **Call.** The runtime calls `await node.process(input_data, projection_intents=())` with a `ModelReducerInput`. If no state machine was loaded, `process` raises `ModelOnexError("FSM contract not loaded")`.
3. **Trigger.** The trigger is `input_data.metadata.trigger`, or `"process"` when that is not set.
4. **Context.** The node builds the context the state machine sees: `input_data` (the payload), `reduction_type`, `operation_id`, and every non-empty metadata field. Metadata keys starting with `_fsm_` are reserved: they are left out of the context and a WARNING `log_event` intent names them.
5. **Transition.** The state machine executor (`src/omnibase_core/utils/util_fsm_executor.py`) picks the transition for the current state and trigger. Exact-state transitions win over wildcard ones (`from_state: "*"`). If a guard condition fails, the machine stays where it is and returns a WARNING `log_event` intent. If no transition matches the trigger, it raises `ModelOnexError`. The node's stored state changes only when the transition succeeds.
6. **Intents.** On success the executor collects intents in this order: the current state's exit actions, the transition's actions, the new state's entry actions, a `persist_state` intent when the machine has `persistence_enabled: true`, and a `record_metric` counter named `fsm.transition`.
7. **Output.** `process` returns a `ModelReducerOutput` whose `intents` tuple holds the reserved-key warnings first, then the state machine's intents, then one `projection_intent` intent for each `ModelProjectionIntent` passed in `projection_intents`.

### The input and output models

`ModelReducerInput[T_Input]` (`src/omnibase_core/models/reducer/model_reducer_input.py`):

| Field | Type and default |
|---|---|
| `data` | `list[T_Input]` (required) |
| `reduction_type` | `EnumReductionType` (required) |
| `operation_id` | `UUID`, generated |
| `conflict_resolution` | `EnumConflictResolution`, default `LAST_WINS` |
| `streaming_mode` | `EnumStreamingMode`, default `BATCH` |
| `batch_size` | `int`, default 1000, greater than 0 and at most 10000 |
| `window_size_ms` | `int`, default 5000, between 1000 and 60000 |
| `metadata` | `ModelReducerMetadata` |
| `timestamp` | `datetime`, set when the input is created |

`ModelReducerOutput[T_Output]` (`model_reducer_output.py`) is frozen and rejects unknown fields. It has `result`, `operation_id`, `reduction_type`, `processing_time_ms` and `items_processed` (all required; the two counters use -1 to mean "unavailable"), `conflicts_resolved`, `streaming_mode`, `batches_processed`, `intents: tuple[ModelIntent, ...]`, `metadata`, `fsm_metadata` and `timestamp`. `NodeReducer.process` passes the input data through as `result`.

`ModelReducerMetadata` (`src/omnibase_core/models/common/model_reducer_metadata.py`) is a Pydantic model, not a dict. Its typed fields are `source`, `trace_id`, `span_id`, `correlation_id`, `group_key`, `partition_id`, `window_id`, `tags` and `trigger`; extra keys are allowed but have no `.get()`, so read fields as attributes.

After a transition, the output carries seven state-machine keys both as typed `fsm_metadata` (`ModelReducerFsmMetadata`) and inside `metadata`: `fsm_state`, `fsm_previous_state`, `fsm_transition_success`, `fsm_transition_name`, `failure_reason` (set when a guard rejected the transition), `failed_conditions` and `error`. `process` raises if any of the seven is missing.

```python
result = await node.process(input_data)
print(result.fsm_metadata.fsm_state)
print(len(result.intents))
```

### Declaring the state machine

The contract field is `state_machine` (`ModelContractReducer`); the older name `state_transitions` is still accepted as an alias. Its value is a `ModelFSMSubcontract` (`src/omnibase_core/models/contracts/subcontracts/model_fsm_subcontract.py`): `version`, `state_machine_name`, `state_machine_version`, `description`, `states`, `initial_state`, `terminal_states`, `error_states`, `transitions`, plus settings such as `persistence_enabled`. Each state needs `version`, `state_name`, `state_type` and `description`; `entry_actions` and `exit_actions` are lists of action names. Each transition needs `version`, `transition_name`, `from_state`, `to_state` and `trigger`, and may carry `conditions` and `actions`. A full, valid block is in the [REDUCER Node Template](../guides/onex-reducer-node-template.md). `validate_fsm_contract(fsm)` in `omnibase_core.utils.util_fsm_executor` returns a list of problems, such as unreachable states or transitions that name undeclared states.

### Thread safety and snapshots

A `NodeReducer` instance keeps the loaded state machine, the current state and the transition history on the instance. Its docstring is explicit: instances are **not thread-safe**, and concurrent access will corrupt the state. Use one instance per thread or your own lock. To hand state to another thread or store it, take an immutable snapshot with `snapshot_state(deep_copy=True)` and load it back with `restore_state(snapshot)`. `get_current_state()`, `get_state_history()` and `is_complete()` read the state.

## Intents

`ModelIntent` (`omnibase_core.models.reducer`) is the intent type both the state machine and orchestrators use. Its fields are `intent_id`, `intent_type` (a string), `target`, `payload`, `priority` (1 to 10, documented as "higher = more urgent", default 1) and optional `lease_id` and `epoch`. The model is frozen.

`payload` must be a typed model that satisfies `ProtocolIntentPayload`; a plain dict does not validate. The ready-made payloads live in `omnibase_core.models.reducer.payloads`, each with a fixed `intent_type`:

| Payload | `intent_type` |
|---|---|
| `ModelPayloadLogEvent` | `log_event` |
| `ModelPayloadMetric` | `record_metric` |
| `ModelPayloadPersistState` | `persist_state` |
| `ModelPayloadPersistResult` | `persist_result` |
| `ModelPayloadWrite` | `write` |
| `ModelPayloadHTTP` | `http_request` |
| `ModelPayloadNotify` | `notify` |
| `ModelPayloadEmitEvent` | `emit_event` |
| `ModelPayloadFSMStateAction` | `fsm_state_action` |
| `ModelPayloadFSMTransitionAction` | `fsm_transition_action` |
| `ModelPayloadFSMCompleted` | `fsm_completed` |
| `ModelPayloadProjectionIntent` | `projection_intent` |
| `ModelPayloadExtension` | `extension` |

```python
from omnibase_core.models.reducer import ModelIntent
from omnibase_core.models.reducer.payloads import ModelPayloadLogEvent

intent = ModelIntent(
    intent_type="log_event",
    target="logging_service",
    payload=ModelPayloadLogEvent(
        level="WARNING",
        message="FSM transition conditions not met",
        context={"fsm": "registration_fsm"},
    ),
    priority=3,
)
```

`ModelIntent` is the open, string-routed tier meant for plugins and extensions. For core infrastructure intents (registration, persistence, lifecycle) `omnibase_core` has a closed set of typed models in `omnibase_core.models.intents`. More detail is in [ModelIntent Architecture](onex-model-intent-architecture.md).

## Rules for a pure reducer

- No I/O: no database, network, file or logging calls in the transition. Describe the side effect as an intent (Form 2) or leave it to the orchestrator (Form 1).
- No hidden inputs: take time and identifiers from the request, not from the clock or a random source. `ModelReducerInput` already carries `timestamp` and `operation_id`.
- No mutation: build the next state with `model_copy(update=...)` or a new model.
- Keep state out of the handler instance in Form 1. In Form 2 the base class holds it, which is why that form is not thread-safe.

[Node Purity Guarantees](onex-node-purity-guarantees.md) describes how purity is checked.

## Testing

Form 1 handlers are tested by building the request and calling `handle()`, then asserting on `output.projections` and that `events`, `intents` and `result` are empty; see [Execution Shape Examples](onex-execution-shape-examples.md#testing-a-handler). For Form 2, test the state machine block on its own with `validate_fsm_contract`, as `omnimarket`'s state-machine tests do for its reducer contracts.

## Current limits

- The two forms disagree about intents: `NodeReducer.process` returns intents, while a reducer handler's `ModelHandlerOutput` may not contain any. Both are in `omnibase_core` today.
- In `omnibase_infra`'s registration reducer contract, a comment notes that no generic handler dispatches `persist_state` intents yet; its handlers persist registration state through a projector directly.
- The intents the executor adds on its own use priority 1 for `persist_state` and 3 for its log and metric intents.

## Related documentation

- [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [ModelIntent Architecture](onex-model-intent-architecture.md)
- [Node Purity Guarantees](onex-node-purity-guarantees.md)
- [Anti-Patterns](onex-anti-patterns.md)
- [Thread Safety in Omnibase Core](../guides/onex-threading.md)
