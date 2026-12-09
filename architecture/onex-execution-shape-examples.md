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

This page shows one real node for each of the five execution shapes defined in [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md). Every example is a node that exists in a public repository (`omnibase_infra` or `omnimarket`); the excerpts are copied from its `contract.yaml` and handler and keep only the keys and lines discussed here (`...` marks omitted code). Read the shapes page first for the rules; this page shows what following them looks like.

## The pattern every example shares

Each node is a directory under `src/<package>/nodes/<node_name>/` holding a `contract.yaml`, a `handlers/` package and its models. Three things in it decide how the node meets the bus:

- **`event_bus.subscribe_topics`** in the contract names the topics the runtime subscribes the node to. The topic's category segment (`evt`, `cmd` or `intent`) is the message category, so the subscribe list is where a node picks its shape.
- **`event_bus.publish_topics`** names what the node may publish; **`terminal_event`** names the topic that signals completion.
- **The handler** is a class with one entry point that takes a typed request model and returns a typed model. In the coding-agent effect below, the handler's docstring says the shared runtime adapter validates the dispatched payload into the request model before it calls `handle()`.

Handlers return one of two things in these examples: a `ModelHandlerOutput` built for their node kind (the registration orchestrator and the reducer), or a bare result model (the branch prune effect, the discovery orchestrator and the coding-agent effect). Both forms are in use.

## Shape 1: Event to Orchestrator

**Node:** `node_registration_orchestrator` in `omnibase_infra` (`src/omnibase_infra/nodes/node_registration_orchestrator/`).

A running node announces itself by publishing an introspection event. The registration orchestrator consumes that fact and decides what registration work follows.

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

The handler for that event (`handlers/handler_node_introspected.py`) takes the typed introspection event and returns an orchestrator output carrying the events and intents of its decision, and nothing else:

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

The handler reads the node's current registration projection, asks a pure service (`decide_introspection`) for the decision, and returns it; when the decision is `no_op`, it returns an empty output. The whole flow is in [Registration Workflow](registration-workflow.md).

## Shape 2: Event to Reducer

**Node:** `node_redeploy_fsm_reducer` in `omnimarket` (`src/omnimarket/nodes/node_redeploy_fsm_reducer/`).

The reducer folds one "phase advanced" fact into the redeploy state and returns the new state as a projection.

```yaml
# contract.yaml (excerpt)
node_type: reducer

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

```python
# handlers/handler_redeploy_fsm.py (excerpt)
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

`advance` is a module-level pure function: it returns a new state with `model_copy(update=...)` and never mutates the old one. The reducer emits no events and no intents; the contract's description says the orchestrator publishes the transition events. The same contract also carries a `state_machine:` block describing the phases, covered in the [REDUCER Node Template](../guides/onex-reducer-node-template.md).

## Shape 3: Intent to Effect

**Node:** `node_branch_prune_effect` in `omnimarket` (`src/omnimarket/nodes/node_branch_prune_effect/`).

The effect deletes remote branches whose pull request is merged or closed (a dry run, which deletes nothing, is its default). Its contract subscribes to the runtime-tick intent topic, so a scheduled run starts from an intent.

```yaml
# contract.yaml (excerpt)
node_type: EFFECT_GENERIC

descriptor:
  node_archetype: effect
  purity: effectful
  idempotent: true

event_bus:
  subscribe_topics:
    - "onex.intent.platform.runtime-tick.v1"
  publish_topics:
    - "onex.evt.omnimarket.branch-prune-completed.v1"

terminal_event: onex.evt.omnimarket.branch-prune-completed.v1
```

```python
# handlers/handler_branch_prune.py (excerpt)
class HandlerBranchPrune:
    def __init__(
        self,
        *,
        host: ProtocolBranchHost | None = None,
        tips: ProtocolTipRecord | None = None,
        policy: ModelBranchPrunePolicy | None = None,
        environ: Mapping[str, str] | None = None,
        now: dt.datetime | None = None,
    ) -> None: ...

    def handle(
        self, request: ModelBranchPruneRequest | ModelRuntimeTick
    ) -> ModelBranchPruneResult: ...
```

Its I/O collaborators (the source-control host and the record of branch tips) are injected through the constructor; with none injected, `handle` returns a `REFUSED` result instead of reaching for a client of its own. The result model is what gets published on the completion topic.

## Shape 4: Command to Orchestrator

**Node:** `node_architecture_discovery_orchestrator` in `omnimarket` (`src/omnimarket/nodes/node_architecture_discovery_orchestrator/`).

A request to run an architecture discovery arrives as a command. The orchestrator coordinates the phases and sends work to an effect over the bus: its contract lists the coding-agent effect's command topics among its publish topics.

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

```python
# handlers/handler_architecture_discovery.py (signature)
def handle(self, request: ModelDiscoveryRequest) -> ModelDiscoveryResult: ...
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

```python
# handlers/handler_coding_agent_invoke.py (excerpt)
async def handle(
    self, command: ModelCodingAgentInvokeCommand
) -> ModelCodingAgentResult:
    ...
    return self.invoke(command)
```

The handler's docstring describes the division of labour: the shared runtime adapter validates the dispatched payload against the contract's request model before calling `handle()`, and wraps the bare `ModelCodingAgentResult` it returns into the effect's `events`. The subprocess and git operations sit behind injected seams so tests can replace them.

## Choosing a shape

```text
What starts the work?
|
+-- A fact that already happened (an evt topic)
|   +-- needs several coordinated steps ------> Event to Orchestrator
|   +-- updates state, no side effects -------> Event to Reducer
|
+-- A request (a cmd topic)
|   +-- needs several coordinated steps ------> Command to Orchestrator
|   +-- one external action ------------------> Command to Effect
|
+-- A request for a side effect (an intent topic)
    +-- -------------------------------------> Intent to Effect
```

| Trigger | Need | Shape | Example above |
|---|---|---|---|
| Event | Multi-step workflow | Event to Orchestrator | Node introspection starts registration |
| Event | State update | Event to Reducer | Phase advance updates redeploy state |
| Intent | Execute a side effect | Intent to Effect | Runtime tick runs a branch prune |
| Command | Multi-step workflow | Command to Orchestrator | Architecture discovery request |
| Command | One external action | Command to Effect | Invoke a coding agent |

Never send a command to a reducer (there is no such shape), and never put I/O in a reducer or compute handler.

## Testing a handler

Because the envelope belongs to the runtime adapter, a handler test builds the request model and calls `handle()` directly, with no bus or broker. From `omnimarket`'s redeploy test suite (`tests/test_golden_chain_redeploy.py`):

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

- The shape table is the design rule, not a check every contract has passed. For example, the registration orchestrator also subscribes to `onex.intent.platform.runtime-tick.v1`, an intent-to-orchestrator pairing that is not one of the five shapes.
- No shape targets a compute node, although the compute node in the [COMPUTE Node Template](../guides/onex-compute-node-template.md) subscribes to a command topic in its contract.

## Related documentation

- [ONEX Canonical Execution Shapes](onex-canonical-execution-shapes.md)
- [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md)
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md)
- [Handler Authoring Guide](../guides/handler-authoring-guide.md)
