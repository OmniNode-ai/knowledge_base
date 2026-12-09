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

Every ONEX node is one of four archetypes: EFFECT, COMPUTE, REDUCER or ORCHESTRATOR. The archetype says what kind of work the node does and what it is allowed to produce. This page is the lookup table: what each archetype may produce, the names each archetype goes by in a contract, the files a node is made of, the contract the scaffold writes and the form of topic names. For the reasoning behind the model, read the [four-node architecture](../architecture/onex-four-node-architecture.md); for writing a handler, the [handler authoring guide](../guides/handler-authoring-guide.md).

## Quick reference

| Archetype | What it is for | `ModelHandlerOutput` allows | Contract `node_type` | `descriptor.node_archetype` | Scaffold `purity` / `idempotent` |
|---|---|---|---|---|---|
| EFFECT | External I/O: network, storage, queues, files | Events | `EFFECT_GENERIC` | `effect` | `impure` / `false` |
| COMPUTE | Pure, deterministic transformation | A typed result | `COMPUTE_GENERIC` | `compute` | `pure` / `true` |
| REDUCER | Folding events into state | Projections | `REDUCER_GENERIC` | `reducer` | `pure` / `true` |
| ORCHESTRATOR | Coordinating a multi-step workflow | Events and intents | `ORCHESTRATOR_GENERIC` | `orchestrator` | `impure` / `false` |

Values in the last three columns are what `onex new node --type <archetype>` writes (`omnibase_core`, `src/omnibase_core/cli/cli_new.py`). The "`ModelHandlerOutput` allows" column is what that model's validator enforces each time one is built (`omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`): EFFECT and ORCHESTRATOR may emit events; only ORCHESTRATOR may emit intents; only REDUCER may emit projections; only COMPUTE returns a result. A handler of the canonical shape that returns its own typed model is classified by the bus runtime instead: a REDUCER's becomes projections (unless the contract declares it under `published_events`, or declares a `state_io` block), and any other node's is published as an event.

COMPUTE and REDUCER are pure: no I/O, and the same input gives the same output. Side effects belong in EFFECT nodes, and an ORCHESTRATOR coordinates the nodes that do the work rather than holding business logic. Some existing code does not yet follow these rules.

## The files of a node

`onex new node <name> --type <archetype>` creates, under `src/<package>/nodes/<name>/`, these files and an empty `__init__.py` in each of the three directories. In paths, `<name>` is the name in snake case (`my-thing` becomes `my_thing`); in class names, `<Name>` is the name in PascalCase.

```text
contract.yaml
node_<name>_<archetype>.py
handlers/handler_<name>.py
models/model_<name>_input.py
models/model_<name>_output.py
```

- `contract.yaml` declares the node: archetype, versions, models, handler binding, topics.
- `handlers/handler_<name>.py` holds the handler class `Handler<Name>` with `handle(self, request: Model<Name>Input) -> Model<Name>Output`. The node's logic lives here.
- `models/` holds one Pydantic model per file, with `extra="forbid"`.
- `node_<name>_<archetype>.py` is a stub class with one method named for the archetype: `compute`, `apply_effect`, `reduce_state` or `orchestrate`.

The contract declares the node's behaviour, including its topics, rather than code hard-coding it; the handler holds the logic; and the node itself is a thin shell with no business logic. Some existing nodes do not yet follow these rules; each of those exceptions is held by a ratchet, a check that lets the number of exceptions fall and never rise.

## The contract

The scaffold's contract template, with its `${...}` placeholders and with the two comment blocks above `handler` and `terminal_event` left out:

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

- `handler_routing.routing_strategy` may be `operation_match`, `payload_type_match` or `topic_pattern`, with a list of `handlers` entries.
- A REDUCER contract declares its state machine under `state_machine` (the older name `state_transitions` is accepted). An ORCHESTRATOR contract declares a workflow under `workflow_coordination.workflow_definition`.

## Topic names

Topics in a contract have the form

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

where `kind` is one of `cmd`, `evt`, `dlq`, `intent`, `snapshot` (`omnibase_core`, `src/omnibase_core/utils/util_topic_suffix.py`). For example, `omnimarket`'s ADR draft node subscribes to `onex.cmd.omnimarket.adr-draft-generation-start.v1` and publishes `onex.evt.omnimarket.adr-draft-generation-completed.v1`. Topics carry no environment prefix; `omnibase_infra` states that "Environment prefixes (dev., prod., etc.) must NOT appear on the wire" (`src/omnibase_infra/topics/__init__.py`).

Topics are declared in the contract; node code does not name them.

## Real examples

In `omnimarket` (`src/omnimarket/nodes/`):

| Archetype | Node | Handler entry point |
|---|---|---|
| EFFECT | `node_agent_message_effect` | `HandlerAgentMessage.handle(request: ModelAgentMessageRequest) -> ModelAgentMessageResult` (async) |
| COMPUTE | `node_adr_draft_generation_compute` | `HandlerADRGeneration.handle(request: ModelADRGenerationRequest) -> ModelADRGenerationResult` |
| REDUCER | `node_andon_stop_reducer` | `HandlerAndonStop.handle(request: ModelStopFoldRequest) -> ModelStopFoldResult` |
| ORCHESTRATOR | `node_adr_canary_orchestrator` | `HandlerCanaryOrchestrator.handle(request: ModelCanaryCommandPayload) -> ModelCanaryReport` (async) |

## Where it lives

- The scaffold and its contract template: `omnibase_core`, `src/omnibase_core/cli/cli_new.py`.
- The topic-name format: `omnibase_core`, `src/omnibase_core/utils/util_topic_suffix.py`.

## Related

- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
- [Handler architecture](../architecture/onex-handler-architecture.md)
- [Node class hierarchy](../architecture/onex-node-class-hierarchy.md)
- [Pure FSM reducer pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [Contract system](../architecture/onex-contract-system.md)
- [Node types (node-building guide)](../guides/onex-node-building-02-node-types.md)
- [ONEX terminology](onex-terminology.md)
