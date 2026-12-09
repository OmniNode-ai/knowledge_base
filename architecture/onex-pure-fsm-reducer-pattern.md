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

A reducer in ONEX is the node kind that holds state. The pattern it follows is a pure state machine: from the current state and its input it computes the next state, and it performs no side effects itself.

An **intent** is a typed description of a side effect ("persist this state", "record this metric"). The reducer returns intents; other nodes execute them. Keeping I/O out of the reducer is what makes it deterministic, replayable and testable without a database or a bus.

There are two ways to write a reducer in the public repositories, and they differ in what they return.

## Form 1: a reducer handler that returns projections

A reducer handler takes one typed request, folds it into state, and returns the new state as a **projection** (a read-optimised copy of the state) through `ModelHandlerOutput.for_reducer`. The output model rejects events, intents and a result from a reducer (`src/omnibase_core/models/dispatch/model_handler_output.py`), so side effects are requested by an orchestrator, not by the reducer.

`node_redeploy_fsm_reducer` in `omnimarket` is a complete example. The request carries the prior state, so the handler keeps nothing between calls. The [REDUCER Node Template](../guides/onex-reducer-node-template.md) walks through building one.

## Form 2: the contract-driven FSM reducer (`NodeReducer`)

`NodeReducer` (`src/omnibase_core/nodes/node_reducer.py`, exported from `omnibase_core.nodes`) is a node base class that runs a state machine declared in the node's contract, with no transition code in Python. Its docstring calls it the "FSM-driven reducer node".

How a call goes through it:

1. **Construction.** `NodeReducer.__init__(container: ModelONEXContainer)` reads `self.contract.state_machine` when the node has a contract with that field, and initialises the state machine at its `initial_state`.
2. **Call.** If no state machine was loaded, `process` raises `ModelOnexError("FSM contract not loaded")`.
3. **Trigger.** The trigger is `input_data.metadata.trigger`, or `"process"` when that is not set.
4. **Transition.** The state machine executor (`src/omnibase_core/utils/util_fsm_executor.py`) picks the transition for the current state and trigger. If no transition matches the trigger, it raises `ModelOnexError`. The node's stored state changes only when the transition succeeds.
5. **Output.** `process` returns a `ModelReducerOutput` whose `intents` tuple holds the state machine's intents, followed by one `projection_intent` intent for each `ModelProjectionIntent` passed in `projection_intents`.

```python
result = await node.process(input_data)
print(result.fsm_metadata.fsm_state)
print(len(result.intents))
```

The contract field is `state_machine` (`ModelContractReducer`); the older name `state_transitions` is still accepted as an alias. Its value is a `ModelFSMSubcontract` (`src/omnibase_core/models/contracts/subcontracts/model_fsm_subcontract.py`).

## Intents

`payload` on a `ModelIntent` must be a typed model that satisfies `ProtocolIntentPayload`; a plain dict does not validate. For example:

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
- No hidden inputs: take time and identifiers from the request, not from the clock or a random source.
- No mutation: build the next state with `model_copy(update=...)` or a new model.

[Node Purity Guarantees](onex-node-purity-guarantees.md) describes how purity is checked. A Form 1 handler can be tested by building the request and calling `handle()`; see [Execution Shape Examples](onex-execution-shape-examples.md#testing-a-handler).

## Where it lives

Both forms are in `omnibase_core`: the handler output rules in `src/omnibase_core/models/dispatch/model_handler_output.py`, and the contract-driven reducer in `src/omnibase_core/nodes/node_reducer.py`.

## Current limits

- In `omnibase_core`, the two forms disagree about intents: `NodeReducer.process` returns intents, while a reducer handler's `ModelHandlerOutput` may not contain any.
- In `omnibase_core`, a `NodeReducer` instance keeps its state on the instance and its docstring says it is not thread-safe, so use one instance per thread or your own lock.

## Related documentation

- [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [ModelIntent Architecture](onex-model-intent-architecture.md)
- [Node Purity Guarantees](onex-node-purity-guarantees.md)
- [Anti-Patterns](onex-anti-patterns.md)
- [Thread Safety in Omnibase Core](../guides/onex-threading.md)
