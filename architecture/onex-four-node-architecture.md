---
type: architecture
status: accepted
date: "2026-09-02"
title: "ONEX Four-Node Architecture Documentation"
topics:
  - omnibase-core
  - four
  - node
  - architecture
refs: []
summary: "Documents the ONEX Four-Node Architecture design pattern and each node's responsibilities in the processing pipeline. Covers v0.4.0 changes, inter-node communication, error handling patterns, performance, monitoring, and testing. Intended for developers building or maintaining nodes within this architecture."
---

# ONEX Four-Node Architecture

ONEX builds every capability from three pieces: a **contract**, a **node** and a **handler**. The node is one of four archetypes — EFFECT, COMPUTE, REDUCER or ORCHESTRATOR — and the archetype decides what the node is allowed to produce. This page explains the four archetypes, how a message travels through a node, and where each part lives in the source. The [repository map and runtime concepts](repository-map-and-runtime-concepts.md) page is the short canonical statement of the same model; this page goes one level deeper.

## The three pieces

- **Contract** — a `contract.yaml` file in the node's directory. It names the node, its archetype, its request and response models, the handler class, and the bus topics it subscribes to and publishes on. Behaviour is declared here, not hard-coded.
- **Node** — a thin declarative shell around the contract. It holds no business logic. Most node directories in `omnimarket` have no node class at all: they hold only the contract, the handlers and the models.
- **Handler** — the class that owns the logic. Its one entry point is `handle(self, request: ModelX) -> ModelY`: one typed request model in, one typed response model out. The [handler architecture](onex-handler-architecture.md) page covers it in detail.

`onex new node` (in `omnibase_core`, `src/omnibase_core/cli/cli_new.py`) generates this shape, plus an empty `__init__.py` in each directory:

```text
<package>/nodes/<node_name>/
  contract.yaml
  node_<node_name>_<archetype>.py
  handlers/handler_<node_name>.py
  models/model_<node_name>_input.py
  models/model_<node_name>_output.py
```

## The four archetypes

| Archetype | What it is for | May produce | Scaffold purity |
|---|---|---|---|
| **EFFECT** | Touching the outside world: network, storage, message queues, files | Events | `impure` |
| **COMPUTE** | Pure, deterministic transformation with no I/O | A typed result | `pure` |
| **REDUCER** | Folding events into state | Projections (materialised read models) | `pure` |
| **ORCHESTRATOR** | Coordinating a multi-step workflow | Events and intents | `impure` |

An **intent** is a typed declaration that some side effect should happen, to be carried out elsewhere. A **projection** is a read model: state kept so that it can be read. The runtime writes the projections a reducer returns.

The "may produce" column is what `ModelHandlerOutput` (`omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`) allows. It carries `events`, `intents`, `projections` and `result`, and its validator rejects any combination the archetype does not allow whenever one is constructed. For example, constructing a reducer output with intents raises a `ModelOnexError` whose message begins:

```text
REDUCER cannot emit intents[] (pure fold - projections[] only).
```

An orchestrator that sets `result` fails with a message that begins `ORCHESTRATOR cannot set result - use events[] and intents[] only.`, and a COMPUTE output without a result fails unless `allow_void_compute=True` is set. A canonical handler usually returns its own typed model instead of a `ModelHandlerOutput`; step 4 below says what the runtime does with that.

The archetype is written in three places in a node, and they should say the same thing:

- the directory name, which usually ends in `_effect`, `_compute`, `_reducer` or `_orchestrator` (for example `node_adr_draft_generation_compute`); not every node in `omnimarket` follows this;
- the contract's `node_type`, which the scaffold writes as the `EnumNodeType` member `EFFECT_GENERIC`, `COMPUTE_GENERIC`, `REDUCER_GENERIC` or `ORCHESTRATOR_GENERIC`. Many contracts in `omnimarket` write the bare word instead (`node_type: compute`); `omnibase_infra` reads only the archetype prefix of `node_type`, ignoring case, when it wires a handler. A contract validated as a `ModelYamlContract` accepts only `EnumNodeType` members, so the bare word fails there;
- the contract's `descriptor.node_archetype`, written in lower case (`effect`, `compute`, `reducer`, `orchestrator`).

`EnumNodeKind` has a fifth member, `RUNTIME_HOST`, for runtime host nodes that manage node lifecycle and execution. It is not one of the four archetypes you choose from.

## How a message moves through a node

1. **The contract declares the topics.** Topics have the form `onex.<kind>.<producer>.<event-name>.v<n>`. The scaffold writes one subscribe topic and one publish topic, with the package and node name filled in for the placeholders:

   ```yaml
   event_bus:
     subscribe_topics:
       - onex.cmd.${package}.${node_name}-requested.v1
     publish_topics:
       - onex.evt.${package}.${node_name}-completed.v1
   ```

   A handler does not choose where its output goes: the contract declares the topics and the runtime resolves them. Topics carry no environment prefix; `omnibase_infra` states that "Environment prefixes (dev., prod., etc.) must NOT appear on the wire" (`src/omnibase_infra/topics/__init__.py`).

2. **The runtime receives a message and picks the handler.** The handler is bound in the contract: the `handler` block names `module`, `class` and `input_model`, and the `handler_routing` block names a `default_handler` (`module:ClassName`) or a list of routing entries. Routing strategies are `operation_match`, `payload_type_match` and `topic_pattern` (`EnumHandlerRoutingStrategy`).

3. **The runtime adapter owns the envelope.** It unwraps the event envelope, validates the payload into the handler's request model and calls `handle(request)`. A handler of the canonical shape never sees the envelope, and the adapter carries the envelope's correlation id into the dispatch result.

4. **The runtime classifies what `handle` returns.** In `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` maps the return value onto the dispatch result:
   - a returned `ModelHandlerOutput` is taken apart into its events, intents and projections, and its `result` (a `ModelIntent` becomes an intent, any other model an event);
   - for a node whose contract `node_type` begins with `REDUCER` (in any case), a returned typed model, or a sequence of them, is treated as projections, unless the returned single model is one the contract's `published_events` declares as an event;
   - for any other node, including a COMPUTE node, a returned typed model is published as an event, and a sequence of models fans out into several events.

5. **The runtime publishes** each event to the topic the contract resolves for it.

Because the handler is only `handle(request) -> response`, it can be tested by constructing a request model and calling the method, with no bus and no broker.

## Each archetype in more detail

### EFFECT

An effect node does the I/O: database writes, HTTP calls, file writes, publishing to an external system. Side effects belong here and nowhere else. The scaffold marks an effect `purity: impure` and `idempotent: false`. An effect handler may be `async def handle(...)` when it awaits I/O, for example `HandlerAgentMessage.handle` in `omnimarket`'s `node_agent_message_effect`.

### COMPUTE

A compute node is a pure function: same input, same output, no I/O. A real example is `omnimarket`'s `node_adr_draft_generation_compute`, whose handler renders a decision record from a typed request:

```python
class HandlerADRGeneration:
    """Render ADR markdown from a ModelDecisionExtraction. Pure, deterministic, no I/O."""

    def handle(self, request: ModelADRGenerationRequest) -> ModelADRGenerationResult:
        ...
```

If a compute node needs to emit events, it is the wrong archetype; make it an effect.

### REDUCER

A reducer folds one event into state and returns the new state; the runtime writes it as a projection. Reducers are pure: they never perform I/O. Where a reducer's states and transitions are a state machine, the machine is declared in the contract as an FSM (finite state machine) subcontract, `ModelFSMSubcontract` (`src/omnibase_core/models/contracts/subcontracts/model_fsm_subcontract.py`: `states`, `initial_state`, `terminal_states`, `error_states`, `transitions`, `operations`, and more). In a reducer contract the field is `state_machine`; the older name `state_transitions` is still accepted as an alias. `omnibase_core` provides `execute_transition` in `src/omnibase_core/utils/util_fsm_executor.py` to run a transition. The [pure FSM reducer pattern](onex-pure-fsm-reducer-pattern.md) page covers this in depth.

### ORCHESTRATOR

An orchestrator coordinates a workflow. It does not hold business logic and does not return a result: it emits events (facts) and intents (requests for work). A workflow can be declared in the contract under `workflow_coordination.workflow_definition` (`ModelContractWorkflowDefinition`), which holds `workflow_metadata`, an `execution_graph` of steps and `coordination_rules`.

Two typed models carry work between nodes:

- `ModelIntent` (`src/omnibase_core/models/reducer/model_intent.py`): `intent_id`, `intent_type`, `target`, `payload`, `priority`, `lease_id`, `epoch`. The payload is a typed model, not a dictionary.
- `ModelAction` (`src/omnibase_core/models/orchestrator/model_action.py`): `action_id`, `action_type`, `target_node_type`, `payload`, `dependencies`, `priority`, `timeout_ms`, `lease_id`, `epoch`, `retry_count`, `metadata`, `created_at`. It is frozen and rejects unknown fields. `action_type` is an `EnumActionType` from `omnibase_core.enums.enum_workflow_execution`: `COMPUTE`, `EFFECT`, `REDUCE`, `ORCHESTRATE`, `CUSTOM`.

## Where it lives

| What | Repository and path |
|---|---|
| Scaffold (`onex new node`) | `omnibase_core`: `src/omnibase_core/cli/cli_new.py` |
| Output constraints (`ModelHandlerOutput`) | `omnibase_core`: `src/omnibase_core/models/dispatch/model_handler_output.py` |
| Archetype enums | `omnibase_core`: `src/omnibase_core/enums/enum_node_kind.py`, `enum_node_type.py`, `enum_node_archetype.py` |
| Handler-routing models | `omnibase_core`: `src/omnibase_core/models/contracts/subcontracts/model_handler_routing_subcontract.py` |
| Runtime wiring and result classification | `omnibase_infra`: `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` |
| Product nodes | `omnimarket`: `src/omnimarket/nodes/` |

## What you can rely on, and the current limits

- **Settled:** the three pieces, the four archetypes, the output constraints of `ModelHandlerOutput`, and the `handle(request) -> response` handler shape for new work.
- **Two reducer surfaces exist.** The handler-level rule is that a reducer produces projections only. The older base class `NodeReducer` has its own output model, `ModelReducerOutput`, which still carries an `intents` tuple. When you write a handler, follow the handler-level rule.
- **Base classes are still in the source.** `NodeEffect`, `NodeCompute`, `NodeReducer`, `NodeOrchestrator` and the `ModelService*` wrappers remain in `omnibase_core`, and many nodes in `omnibase_infra` and some in `omnimarket` subclass the first four. The scaffold does not use them. See the [node class hierarchy](onex-node-class-hierarchy.md).
- **The migration is incomplete.** Some handlers on disk do not yet match the canonical shape. New work should. In `omnibase_core` a pre-commit hook runs the handler-shape check on node files; it is not wired as a gate in every repository.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Handler architecture](onex-handler-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Pure FSM reducer pattern](onex-pure-fsm-reducer-pattern.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
- [Node types (node-building guide)](../guides/onex-node-building-02-node-types.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
