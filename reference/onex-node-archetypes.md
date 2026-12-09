---
type: reference
status: current
date: "2026-09-02"
title: "Node Archetypes Reference"
topics:
  - omnibase-core
  - node
  - archetypes
refs: []
---

# Node Archetypes Reference

Every ONEX node is one of four archetypes: EFFECT, COMPUTE, REDUCER or ORCHESTRATOR. The archetype says what kind of work the node does and what it is allowed to produce. This page is the lookup table: the names each archetype goes by in a contract and in code, the files a node is made of, and the rules that apply to each. For the reasoning behind the model, read the [four-node architecture](../architecture/onex-four-node-architecture.md); for writing a handler, the [handler authoring guide](../guides/handler-authoring-guide.md).

## Quick reference

| Archetype | What it is for | `ModelHandlerOutput` allows | Contract `node_type` | `descriptor.node_archetype` | Scaffold `purity` / `idempotent` |
|---|---|---|---|---|---|
| EFFECT | External I/O: network, storage, queues, files | Events | `EFFECT_GENERIC` | `effect` | `impure` / `false` |
| COMPUTE | Pure, deterministic transformation | A typed result | `COMPUTE_GENERIC` | `compute` | `pure` / `true` |
| REDUCER | Folding events into state | Projections | `REDUCER_GENERIC` | `reducer` | `pure` / `true` |
| ORCHESTRATOR | Coordinating a multi-step workflow | Events and intents | `ORCHESTRATOR_GENERIC` | `orchestrator` | `impure` / `false` |

Values in the last three columns are what `onex new node --type <archetype>` writes (`omnibase_core`, `src/omnibase_core/cli/cli_new.py`). The "`ModelHandlerOutput` allows" column is what that model's validator enforces when one is built (see [Output constraints](#output-constraints)). In short: EFFECT and ORCHESTRATOR may emit events; only ORCHESTRATOR may emit intents; only REDUCER may emit projections; only COMPUTE returns a result. A handler that returns its own typed model is classified by the runtime instead: a REDUCER's becomes projections and any other node's is published as an event.

## The files of a node

`onex new node <name> --type <archetype>` creates, under `src/<package>/nodes/<name>/`:

```text
contract.yaml
node_<name>_<archetype>.py
handlers/handler_<name>.py
models/model_<name>_input.py
models/model_<name>_output.py
```

- `contract.yaml` declares the node: archetype, versions, models, handler binding, topics.
- `handlers/handler_<name>.py` holds the handler class `Handler<Name>` with `handle(self, request: Model<Name>Input) -> Model<Name>Output`. All logic lives here.
- `models/` holds one Pydantic model per file, with `extra="forbid"`.
- `node_<name>_<archetype>.py` is a stub class with one method named for the archetype: `compute`, `apply_effect`, `reduce_state` or `orchestrate`. Most node directories in `omnimarket` have no node file at all.

The scaffold also writes an empty `__init__.py` in each directory. Product nodes are usually named for their archetype: `node_<name>_effect`, `node_<name>_compute`, `node_<name>_reducer`, `node_<name>_orchestrator`; some are not.

## The contract

The scaffold's contract template, with its `${...}` placeholders:

```yaml
name: ${node_name}

# Archetype as EnumNodeType names it. The friendly name is descriptor.node_archetype.
node_type: ${node_type_enum}

# Versions are structured semver, not strings.
contract_version: {major: 1, minor: 0, patch: 0}
node_version: {major: 0, minor: 1, patch: 0}

input_model: ${package}.nodes.${node_name}.models.model_${node_name}_input.${input_class}
output_model: ${package}.nodes.${node_name}.models.model_${node_name}_output.${output_class}

handler:
  module: ${handler_module}
  class: ${handler_class}
  input_model: ${package}.nodes.${node_name}.models.model_${node_name}_input.${input_class}

handler_routing:
  default_handler: ${handler_module}:${handler_class}

terminal_event: onex.evt.${package}.${node_name}-completed.v1

descriptor:
  node_archetype: ${node_type}
  purity: ${purity}
  runtime_profiles:
    - ${runtime_profile}
  idempotent: ${idempotent}
  timeout_ms: 30000

event_bus:
  subscribe_topics:
    - onex.cmd.${package}.${node_name}-requested.v1
  publish_topics:
    - onex.evt.${package}.${node_name}-completed.v1

golden_path: []
dod_evidence: []
```

Rules worth knowing:

- When a contract is validated as a `ModelYamlContract`, `node_type` is resolved through `EnumNodeType`, matching name or value without regard to case. The bare word `compute` is not a member and fails there; use `COMPUTE_GENERIC` and put the friendly name in `descriptor.node_archetype`. Many contracts in `omnimarket` do write the bare word, and `omnibase_infra` reads only the archetype prefix of `node_type` when it wires a handler.
- `contract_version` and `node_version` are `ModelSemVer` values, written as mappings. A string such as `"1.0.0"` is rejected.
- `handler_routing.routing_strategy` may be `operation_match`, `payload_type_match` or `topic_pattern`, with a list of `handlers` entries, instead of a single `default_handler`.
- A REDUCER contract declares its state machine under `state_machine` (the older name `state_transitions` is accepted). An ORCHESTRATOR contract declares a workflow under `workflow_coordination.workflow_definition`.

## Topic names

Topics in a contract have the form

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

where `kind` is one of `cmd`, `evt`, `dlq`, `intent`, `snapshot` (`omnibase_core`, `src/omnibase_core/utils/util_topic_suffix.py`). For example, `omnimarket`'s ADR draft node subscribes to `onex.cmd.omnimarket.adr-draft-generation-start.v1` and publishes `onex.evt.omnimarket.adr-draft-generation-completed.v1`. Topics carry no environment prefix such as `dev.` or `prod.`. The `producer` and `event-name` segments allow lowercase letters, digits and hyphens only, so a scaffolded topic that carries an underscore from the node name (for example `my_thing-requested`) is not in this format and needs its underscores changed to hyphens. A handler does not choose its output topic: the contract declares it and the runtime resolves it.

## Output constraints

`ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`) carries `events`, `intents`, `projections` and `result`, and its validator rejects any field the archetype may not use, raising a `ModelOnexError` whose message begins, for example, `REDUCER cannot emit intents[] (pure fold - projections[] only).` Construct it through its per-archetype builders, which require the causality fields `input_envelope_id` and `correlation_id`. From the module's own docstring:

```python
output = ModelHandlerOutput.for_reducer(
    input_envelope_id=uuid4(),
    correlation_id=uuid4(),
    handler_id="user-state-reducer",
    projections=(user_projection,),
)
```

The other builders are `for_orchestrator`, `for_effect`, `for_compute` and `for_void_compute`. A canonical handler returns its own typed response model instead and lets the runtime classify it; see [handler architecture](../architecture/onex-handler-architecture.md#what-a-handler-may-return).

## Classification enums

Three enums in `omnibase_core.enums` name node kinds. They are distinct:

| Enum | Module | Members | Used for |
|---|---|---|---|
| `EnumNodeKind` | `enum_node_kind` | `EFFECT`, `COMPUTE`, `REDUCER`, `ORCHESTRATOR`, `RUNTIME_HOST` | High-level classification; `RUNTIME_HOST` is for runtime host nodes |
| `EnumNodeType` | `enum_node_type` | `EFFECT_GENERIC`, `COMPUTE_GENERIC`, `REDUCER_GENERIC`, `ORCHESTRATOR_GENERIC`, `RUNTIME_HOST_GENERIC`, and more specific types | The contract's `node_type` field |
| `EnumNodeArchetype` | `enum_node_archetype` | `COMPUTE`, `EFFECT`, `REDUCER`, `ORCHESTRATOR` (values in lower case) | The contract's `descriptor.node_archetype` |

## Base classes

`omnibase_core.nodes` still exports `NodeEffect`, `NodeCompute`, `NodeReducer` and `NodeOrchestrator`, each constructed with a `ModelONEXContainer`, and `omnibase_core` has four `ModelService*` wrappers over them. The scaffold uses none of them; see the [node class hierarchy](../architecture/onex-node-class-hierarchy.md) for who uses them.

## Real examples

In `omnimarket` (`src/omnimarket/nodes/`):

| Archetype | Node | Handler entry point |
|---|---|---|
| EFFECT | `node_agent_message_effect` | `HandlerAgentMessage.handle(request: ModelAgentMessageRequest) -> ModelAgentMessageResult` (async) |
| COMPUTE | `node_adr_draft_generation_compute` | `HandlerADRGeneration.handle(request: ModelADRGenerationRequest) -> ModelADRGenerationResult` |
| REDUCER | `node_andon_stop_reducer` | `HandlerAndonStop.handle(request: ModelStopFoldRequest) -> ModelStopFoldResult` |
| ORCHESTRATOR | `node_adr_canary_orchestrator` | `HandlerCanaryOrchestrator.handle(request: ModelCanaryCommandPayload) -> ModelCanaryReport` (async) |

## Related

- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
- [Handler architecture](../architecture/onex-handler-architecture.md)
- [Node class hierarchy](../architecture/onex-node-class-hierarchy.md)
- [Pure FSM reducer pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [Contract system](../architecture/onex-contract-system.md)
- [Node types (node-building guide)](../guides/onex-node-building-02-node-types.md)
- [ONEX terminology](onex-terminology.md)
