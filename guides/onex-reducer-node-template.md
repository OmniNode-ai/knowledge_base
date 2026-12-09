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

A REDUCER node holds state. It receives an event, folds it into the current state with a pure function, and hands back the new state. The background is in [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md); this page is the practical template.

The template follows a real node, `node_redeploy_fsm_reducer` in the public `omnimarket` repository (`src/omnimarket/nodes/node_redeploy_fsm_reducer/`). It folds "a deploy phase finished" events into a redeploy state and trips a circuit breaker after repeated failures. The excerpts below are copied from it; replace its names with your own. The node's directory holds:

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

## What a reducer may return

For a reducer, `ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`) allows:

| Output field | Allowed? |
|---|---|
| `projections` | Yes: the new state, as a tuple |
| `events` | No |
| `intents` | No |
| `result` | No |

Building a reducer output with events, intents or a result raises `ModelOnexError` with error code `CONTRACT_VIOLATION`. `ModelHandlerOutput.for_reducer(...)` only accepts `projections`, so using the builder avoids the mistake.

## 1. The contract (`contract.yaml`)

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

When you adapt it, subscribe to an **event** topic (an `evt` segment): a reducer folds facts, and there is no execution shape that sends a command to a reducer (see [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)).

## 2. The request model (`models/`)

The request carries everything the fold needs, including the prior state, so the handler keeps nothing between calls. The model is frozen and rejects unknown fields.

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

## Next step

To create a node's files with the scaffold instead of by hand, see [Build Your First Node](omnibase-core-first-node.md), which walks through the scaffold, `onex init` and `onex validate` for a compute node.

## Current limits

- Two return styles are in use. The scaffold's reducer handler returns its own output model; the `omnimarket` node above returns `ModelHandlerOutput.for_reducer`. Both run, and the output checks above apply to the second.

## Related documentation

- [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)
- [Node Class Hierarchy Guide](../architecture/onex-node-class-hierarchy.md)
- [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md)
- [Handler Authoring Guide](handler-authoring-guide.md)
- [Build Your First Node](omnibase-core-first-node.md)
