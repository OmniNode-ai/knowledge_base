---
type: architecture
status: accepted
date: "2026-09-02"
title: "Execution Shape Examples"
topics:
  - omnibase-core
  - execution
  - shape
  - examples
refs: []
---

# Execution Shape Examples

## What this page is

This page shows one real node for each of the execution shapes defined in [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md). Every example is a node that exists in a public repository (`omnibase_infra` or `omnimarket`); the excerpts are copied from its `contract.yaml` and handler and keep only the lines discussed here (`...` marks omitted lines). Read the shapes page first for the rules.

## How a node meets the bus

A node's contract decides which messages reach it:

1. **`event_bus.subscribe_topics`** names the topics the runtime subscribes the node to. The topic's category segment (`evt`, `cmd` or `intent`) is the message category, so the subscribe list is where a node picks its shape.
2. **`event_bus.publish_topics`** names what the node may publish, and **`terminal_event`** names the topic that signals completion.
3. **The handler** takes the typed request and returns a typed model.

## Shape 1: Event to Orchestrator

**Node:** `node_registration_orchestrator` in `omnibase_infra` (`src/omnibase_infra/nodes/node_registration_orchestrator/`).

```yaml
# contract.yaml (excerpt)
event_bus:
  subscribe_topics:
    - "onex.evt.platform.node-introspection.v1"
    # ...
  publish_topics:
    - "onex.evt.platform.node-registration-result.v1"
    - "onex.evt.platform.node-registration-initiated.v1"
    - "onex.evt.platform.node-registration-accepted.v1"
    - "onex.evt.platform.node-registration-rejected.v1"
    # ...
```

The handler for that event (`handlers/handler_node_introspected.py`) returns an orchestrator output carrying the events and intents of its decision, with empty projections and no result:

```python
async def handle(
    self,
    request: ModelInjectedRequest[ModelNodeIntrospectionEvent],
) -> ModelHandlerOutput[object]:
    ...
    return ModelHandlerOutput(
        input_envelope_id=request.input_id,
        correlation_id=correlation_id,
        handler_id=self.handler_id,
        node_kind=self.node_kind,
        events=decision.events,
        intents=decision.intents,
        projections=(),
        result=None,
        processing_time_ms=processing_time_ms,
        timestamp=now,
    )
```

## Shape 2: Event to Reducer

**Node:** `node_redeploy_fsm_reducer` in `omnimarket` (`src/omnimarket/nodes/node_redeploy_fsm_reducer/`).

```yaml
# contract.yaml (excerpt)
node_type: reducer
# ...
terminal_event: onex.evt.omnimarket.redeploy-fsm-state-updated.v1

event_bus:
  subscribe_topics:
    - onex.evt.omnimarket.redeploy-phase-advance.v1
  publish_topics:
    - onex.evt.omnimarket.redeploy-fsm-state-updated.v1
```

Its handler folds the event into the redeploy state with `advance`, a module-level pure function that returns a new state with `model_copy(update=...)` and never mutates the old one, and returns the new state as a projection through `ModelHandlerOutput.for_reducer`. The reducer emits no events and no intents; the contract's description says the orchestrator publishes the transition events. The [REDUCER Node Template](../guides/onex-reducer-node-template.md) walks through this node.

## Shape 3: Intent to Effect

**Node:** `node_branch_prune_effect` in `omnimarket` (`src/omnimarket/nodes/node_branch_prune_effect/`).

```yaml
# contract.yaml (excerpt)
node_type: EFFECT_GENERIC
# ...
event_bus:
  subscribe_topics:
    - "onex.intent.platform.runtime-tick.v1"
  publish_topics:
    - "onex.evt.omnimarket.branch-prune-completed.v1"

terminal_event: onex.evt.omnimarket.branch-prune-completed.v1
```

Its I/O collaborators (the source-control host and the record of branch tips) are injected through the handler's constructor; with none injected, `handle` returns a `REFUSED` result instead of reaching for a client of its own. The result model is what gets published on the completion topic.

## Shape 4: Command to Orchestrator

**Node:** `node_architecture_discovery_orchestrator` in `omnimarket` (`src/omnimarket/nodes/node_architecture_discovery_orchestrator/`).

```yaml
# contract.yaml (excerpt)
node_type: ORCHESTRATOR_GENERIC

terminal_event: onex.evt.omnimarket.architecture-discovery-completed.v1

event_bus:
  subscribe_topics: [onex.cmd.omnimarket.architecture-discovery-requested.v1]
  publish_topics:
    - onex.evt.omnimarket.architecture-discovery-completed.v1
    - onex.cmd.omnibase-infra.coding-agent-effect-invoke.v1
    - onex.cmd.omnibase-infra.coding-agent-workspace-validate.v1
```

## Shape 5: Command to Effect

**Node:** `node_coding_agent_invoke_effect` in `omnibase_infra` (`src/omnibase_infra/nodes/node_coding_agent_invoke_effect/`).

This is the effect the orchestrator in Shape 4 sends commands to. It runs a coding-agent command-line tool in a workspace and reports what changed.

```yaml
# contract.yaml (excerpt)
node_type: EFFECT_GENERIC

terminal_event: onex.evt.omnibase-infra.coding-agent-invoke-completed.v1

event_bus:
  subscribe_topics:
    - onex.cmd.omnibase-infra.coding-agent-effect-invoke.v1
  publish_topics:
    - onex.evt.omnibase-infra.coding-agent-invoke-completed.v1
    - onex.evt.omnibase-infra.coding-agent-invoke-failed.v1
```

The handler's docstring describes the division of labour: the shared runtime adapter validates the dispatched payload against the contract's request model before calling `handle()`, and wraps the bare `ModelCodingAgentResult` it returns into the effect's `events`. The subprocess and git operations sit behind injected seams so tests can replace them.

## Choosing a shape

| Trigger | Need | Shape | Example above |
|---|---|---|---|
| Event | Multi-step workflow | Event to Orchestrator | Node introspection starts registration |
| Event | State update | Event to Reducer | Phase advance updates redeploy state |
| Intent | Execute a side effect | Intent to Effect | Runtime tick runs a branch prune |
| Command | Multi-step workflow | Command to Orchestrator | Architecture discovery request |
| Command | One external action | Command to Effect | Invoke a coding agent |

## Testing a handler

A handler test builds the request model and calls `handle()` directly. From `omnimarket`'s redeploy test suite (`tests/test_golden_chain_redeploy.py`):

```python
handler = HandlerRedeployFsm()
state = start_state(_make_command())
command = ModelRedeployAdvanceCommand(state=state, phase_success=True)
output = await handler.handle(command)

assert output.node_kind == EnumNodeKind.REDUCER
assert len(output.projections) == 1
# ...
# REDUCER must not emit events/intents/result.
assert output.events == ()
assert output.intents == ()
assert output.result is None
```

## Current limits

- In `omnibase_infra`, the registration orchestrator's contract also subscribes to `onex.intent.platform.runtime-tick.v1`, an intent-to-orchestrator pairing that is not one of the shapes.

## Related documentation

- [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md)
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md)
- [Handler Authoring Guide](../guides/handler-authoring-guide.md)
