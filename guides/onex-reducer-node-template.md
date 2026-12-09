---
type: guide
status: current
date: "2026-09-02"
title: "REDUCER Node Template"
topics:
  - omnibase-core
  - reducer
  - node
  - template
refs: []
summary: "A template for the unified REDUCER node pattern, where FSM-driven state transitions are defined in YAML contracts and nodes emit intents rather than direct side effects. Lists output constraints, directory structure, template files, and usage instructions. For developers creating new REDUCER nodes."
---

# REDUCER Node Template

## Overview

A REDUCER node holds state. It receives an event, folds it into the current state with a pure function, and hands back the new state. It performs no I/O and asks for no side effects; when something must happen as a result, an orchestrator publishes it. The background is in [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md); this page is the practical template.

The template follows a real node, `node_redeploy_fsm_reducer` in the public `omnimarket` repository (`src/omnimarket/nodes/node_redeploy_fsm_reducer/`). It folds "a deploy phase finished" events into a redeploy state and trips a circuit breaker after repeated failures. The excerpts below are copied from it; replace its names with your own.

## What a reducer may return

`ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`), the return type for handlers in the dispatch engine, checks its fields against the node kind. For a reducer:

| Output field | Allowed? |
|---|---|
| `projections` | Yes: the new state, as a tuple |
| `events` | No |
| `intents` | No |
| `result` | No |

Building a reducer output with events, intents or a result raises `ModelOnexError` with error code `CONTRACT_VIOLATION`. `ModelHandlerOutput.for_reducer(...)` only accepts `projections`, so using the builder avoids the mistake.

## Start from the scaffold

`omnibase_core`'s command line creates the files for a new node inside a project:

```bash
onex new node redeploy-tracker --type reducer
```

It writes, under `src/<package>/nodes/redeploy_tracker/`:

```text
__init__.py
contract.yaml
node_redeploy_tracker_reducer.py
handlers/__init__.py
handlers/handler_redeploy_tracker.py
models/__init__.py
models/model_redeploy_tracker_input.py
models/model_redeploy_tracker_output.py
```

The generated handler has the canonical shape, `handle(self, request: ModelRedeployTrackerInput) -> ModelRedeployTrackerOutput`, and returns an empty output model. The generated `node_redeploy_tracker_reducer.py` holds a class with one `reduce_state` method that raises `NotImplementedError`; business logic goes in the handler, not there. [Build Your First Node](omnibase-core-first-node.md) walks through the scaffold, `onex init` and `onex validate` for a compute node; the steps are the same for a reducer.

The finished `omnimarket` node has a flatter layout with no node class at all:

```text
node_redeploy_fsm_reducer/
  __init__.py
  contract.yaml
  metadata.yaml
  handlers/__init__.py
  handlers/handler_redeploy_fsm.py
  models/__init__.py
  models/model_redeploy_advance_command.py
```

## 1. The contract (`contract.yaml`)

The contract declares the node's identity, how the runtime finds its handler, the topics it uses, and (optionally) its state machine in machine-readable form. Versions are structured, not strings.

```yaml
name: node_redeploy_fsm_reducer
contract_version: {major: 1, minor: 0, patch: 0}
node_type: reducer
node_version: {major: 1, minor: 0, patch: 0}

handler_routing:
  routing_strategy: operation_match
  handlers:
    - operation: "redeploy.fsm.advance"
      handler:
        name: HandlerRedeployFsm
        module: omnimarket.nodes.node_redeploy_fsm_reducer.handlers.handler_redeploy_fsm

handler:
  module: omnimarket.nodes.node_redeploy_fsm_reducer.handlers.handler_redeploy_fsm
  class: HandlerRedeployFsm
  input_model: omnimarket.nodes.node_redeploy_fsm_reducer.models.model_redeploy_advance_command.ModelRedeployAdvanceCommand

descriptor:
  node_archetype: reducer
  purity: pure
  idempotent: true
  timeout_ms: 2000

terminal_event: onex.evt.omnimarket.redeploy-fsm-state-updated.v1

event_bus:
  subscribe_topics:
    - onex.evt.omnimarket.redeploy-phase-advance.v1
  publish_topics:
    - onex.evt.omnimarket.redeploy-fsm-state-updated.v1
```

Points to keep when you adapt it:

- Subscribe to an **event** topic (an `evt` segment). A reducer folds facts; there is no execution shape that sends a command to a reducer (see [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)).
- `descriptor.purity: pure` and `idempotent: true` describe a reducer correctly; the scaffold writes the same values.
- The scaffold writes `node_type: REDUCER_GENERIC`, the `EnumNodeType` member, with the readable archetype in `descriptor.node_archetype`; this contract writes `node_type: reducer`.

### The optional `state_machine` block

The contract may also describe the reducer's states and transitions. The field is `state_machine` (the older name `state_transitions` is accepted as an alias) and its value is validated as a `ModelFSMSubcontract`. The `omnimarket` node's block starts like this (two of its eight states and two of its transitions shown):

```yaml
state_machine:
  version: {major: 1, minor: 0, patch: 0}
  state_machine_name: redeploy_fsm_reducer
  state_machine_version: {major: 1, minor: 0, patch: 0}
  description: "redeploy_fsm_reducer"
  initial_state: idle
  terminal_states: [done, failed]
  error_states: [failed]
  persistence_enabled: true
  states:
    - version: {major: 1, minor: 0, patch: 0}
      state_name: idle
      state_type: operational
      description: "Awaiting a redeploy phase advance."
      required_data: []
    - version: {major: 1, minor: 0, patch: 0}
      state_name: failed
      state_type: terminal
      description: "Circuit breaker tripped after consecutive phase failures."
      is_terminal: true
      is_recoverable: false
      required_data: []
  transitions:
    - version: {major: 1, minor: 0, patch: 0}
      transition_name: idle_to_sync_clones_on_phase_success
      from_state: idle
      to_state: sync_clones
      trigger: phase_success
    - version: {major: 1, minor: 0, patch: 0}
      transition_name: idle_to_failed_on_circuit_breaker
      from_state: idle
      to_state: failed
      trigger: circuit_breaker
```

Every state needs `version`, `state_name`, `state_type` and `description`; every transition needs `version`, `transition_name`, `from_state`, `to_state` and `trigger`. `entry_actions` and `exit_actions`, when used, are lists of action names. Check the block by awaiting `validate_fsm_contract` from `omnibase_core.utils.util_fsm_executor` (an async function), which returns a list of problems such as unreachable states and transitions to undeclared states; it returns an empty list for this node's block.

In this node the block documents the transitions; the handler below implements them. A reducer whose behaviour lives entirely in this block, with no handler code, uses the `NodeReducer` base class instead, described in the pattern page.

## 2. The request model (`models/`)

The request carries everything the fold needs, including the prior state, so the handler keeps nothing between calls. Models are frozen and reject unknown fields.

```python
from pydantic import BaseModel, ConfigDict, Field

from omnimarket.events.runtime_deployment import ModelRedeployState


class ModelRedeployAdvanceCommand(BaseModel):
    """One phase-advance event folded into the redeploy FSM state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: ModelRedeployState = Field(
        ..., description="Prior FSM state to advance from."
    )
    phase_success: bool = Field(
        ..., description="True if the just-completed phase succeeded."
    )
    error_message: str | None = Field(
        default=None, description="Error from the failing phase, if any."
    )
```

## 3. The handler (`handlers/`)

Put the transition in a pure function and keep the handler class to one `handle` method that calls it and returns the projection:

```python
from uuid import uuid4

from omnibase_core.models.dispatch.model_handler_output import ModelHandlerOutput

HANDLER_ID = "redeploy-fsm-reducer"


class HandlerRedeployFsm:
    """Pure reducer: fold one phase-advance event into the FSM state projection."""

    async def handle(
        self, request: ModelRedeployAdvanceCommand
    ) -> ModelHandlerOutput[None]:
        """Advance the FSM by one phase and emit the new state as a projection."""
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

`advance(state, phase_success, error_message=None)` builds the next state with `state.model_copy(update=...)`: on success it moves to the next phase and resets the failure counter; on failure it retries in place until `max_consecutive_failures` is reached, then moves to `FAILED`. It raises `ValueError` when asked to advance from a terminal phase.

The handler never imports or returns an event envelope; as the module docstring says, the runtime adapter unwraps the event and hands the handler the typed request.

## 4. Tests

Construct the request, call `handle`, and assert on the projection and on the empty fields. From `omnimarket`'s `tests/test_golden_chain_redeploy.py`:

```python
handler = HandlerRedeployFsm()
state = start_state(_make_command())
command = ModelRedeployAdvanceCommand(state=state, phase_success=True)
output = await handler.handle(command)

assert output.node_kind == EnumNodeKind.REDUCER
assert len(output.projections) == 1
projected = output.projections[0]
assert isinstance(projected, ModelRedeployState)
assert projected.current_phase == EnumRedeployPhase.SYNC_CLONES
assert output.correlation_id == state.correlation_id
# REDUCER must not emit events/intents/result.
assert output.events == ()
assert output.intents == ()
assert output.result is None
```

Test the pure function the same way, with no handler: walk the success path to the end state, and check that the circuit breaker trips after the configured number of failures.

## Checklist

- [ ] The contract subscribes to an event topic and names a `terminal_event`.
- [ ] `descriptor` says `node_archetype: reducer`, `purity: pure`, `idempotent: true`.
- [ ] The request model carries the prior state; models use `frozen=True, extra="forbid"`.
- [ ] The transition is a pure function that returns a new state and never mutates the old one.
- [ ] The handler returns `ModelHandlerOutput.for_reducer(..., projections=(...))` and nothing else.
- [ ] No database, network, file or bus calls anywhere in the handler or the transition.
- [ ] If there is a `state_machine` block, awaiting `validate_fsm_contract` returns an empty list.

## Current limits

- Two return styles are in use. The scaffold's reducer handler returns its own output model; the `omnimarket` node above returns `ModelHandlerOutput.for_reducer`. Both run, and the output checks above apply to the second.
- Contracts in the public repositories write `input_model` in two forms: the scaffold writes a dotted path string, and some `omnimarket` contracts, including this one, write a `{name, module}` map.

## Related documentation

- [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)
- [Node Class Hierarchy Guide](../architecture/onex-node-class-hierarchy.md)
- [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md)
- [Handler Authoring Guide](handler-authoring-guide.md)
- [Build Your First Node](omnibase-core-first-node.md)
