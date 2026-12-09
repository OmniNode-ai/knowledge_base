---
type: architecture
status: accepted
date: "2026-09-02"
title: "Node Class Hierarchy Guide"
topics:
  - omnibase-core
  - node
  - class
  - hierarchy
refs: []
summary: "Explains the three tiers of node base classes in omnibase_core: ModelService wrappers for recommended use, Node classes for advanced control, and NodeCoreBase for experts. Includes a decision matrix, feature comparison, migration paths, and common scenarios. For developers choosing which base class to build on."
---

# Node Class Hierarchy

`omnibase_core` ships a set of Python base classes for nodes: an abstract root, one class per archetype, and four "service" wrappers that add mixins. This page describes what those classes are, what each one adds, and how the current code uses them. The scaffold (`onex new node`) does not use any of them: it generates a contract, a handler and its models, and the handler is a plain class with `handle(self, request: ModelX) -> ModelY`. The classes below are still in the source and still run existing nodes, so you need to recognise them when you read code. Which one you extend, if any, depends on the repository you work in; see "What the code actually uses".

## The three levels

```text
NodeCoreBase                                  (abstract root)
├── NodeCompute       ── ModelServiceCompute
├── NodeEffect        ── ModelServiceEffect
├── NodeReducer       ── ModelServiceReducer
└── NodeOrchestrator  ── ModelServiceOrchestrator
```

### NodeCoreBase

`NodeCoreBase` (`omnibase_core.infrastructure.node_core_base`) is an abstract base class. Its docstring describes container-based dependency injection, lifecycle event emission and metadata tracking, and the lifecycle `initialize → process → complete → cleanup`. It is not exported from `omnibase_core.nodes`; import it from its own module.

### The four archetype classes

Each takes the dependency-injection container in its constructor, `__init__(self, container: ModelONEXContainer)`, and each has one entry point, `process`, that takes a typed input model and returns a typed output model. They are exported lazily from `omnibase_core.nodes`.

| Class | Module | Bases | Entry point |
|---|---|---|---|
| `NodeCompute` | `omnibase_core.nodes.node_compute` | `NodeCoreBase`, `MixinHandlerRouting` | `async process(input_data: ModelComputeInput) -> ModelComputeOutput` |
| `NodeEffect` | `omnibase_core.nodes.node_effect` | `NodeCoreBase`, `MixinEffectExecution`, `MixinHandlerRouting`, `MixinNodeDispatch` | `async process(input_data: ModelEffectInput) -> ModelEffectOutput` |
| `NodeReducer` | `omnibase_core.nodes.node_reducer` | `NodeCoreBase`, `MixinFSMExecution` | `async process(input_data: ModelReducerInput, projection_intents=()) -> ModelReducerOutput` |
| `NodeOrchestrator` | `omnibase_core.nodes.node_orchestrator` | `NodeCoreBase`, `MixinWorkflowExecution`, `MixinHandlerRouting`, `MixinNodeDispatch` | `async process(input_data: ModelOrchestratorInput) -> ModelOrchestratorOutput` |

The effect, reducer and orchestrator classes are contract-driven: their docstrings describe nodes built "entirely from YAML contracts without custom Python code". `NodeEffect` runs the operations, retry policies and circuit breakers of an effect subcontract (`ModelEffectSubcontract`); `NodeReducer` runs the state machine of an FSM subcontract; `NodeOrchestrator` runs a workflow definition. `NodeCompute` is a pure computation node whose caching, timing and parallelism are optional and injected through protocols.

### The service wrappers

The four `ModelService*` classes combine an archetype class with a service mixin and a fixed set of feature mixins. They are importable from `omnibase_core.nodes.node_service_<archetype>` or together from `omnibase_core.infrastructure.infra_bases`.

| Wrapper | Composition, in method-resolution order |
|---|---|
| `ModelServiceCompute` | `MixinNodeService`, `NodeCompute`, `MixinHealthCheck`, `MixinCaching`, `MixinMetrics` |
| `ModelServiceEffect` | `MixinNodeService`, `NodeEffect`, `MixinHealthCheck`, `MixinEventBus`, `MixinMetrics` |
| `ModelServiceReducer` | `MixinNodeService`, `NodeReducer`, `MixinHealthCheck`, `MixinCaching`, `MixinMetrics` |
| `ModelServiceOrchestrator` | `MixinNodeService`, `NodeOrchestrator`, `MixinHealthCheck`, `MixinEventBus`, `MixinMetrics` |

## Input and output models

The `process` methods take and return models that `omnibase_core.nodes` exports: `ModelComputeInput` and `ModelComputeOutput`, `ModelEffectInput` and `ModelEffectOutput`, `ModelReducerInput` and `ModelReducerOutput`, `ModelOrchestratorInput` and `ModelOrchestratorOutput`. Read the model before you construct one; their fields change.

`ModelReducerOutput` has an `intents` field. That belongs to this base-class surface. At the handler level a reducer produces projections only (see [handler architecture](onex-handler-architecture.md)).

## What the code actually uses

None of the four `ModelService*` wrappers is referenced under `src/` in `omnibase_infra` or `omnimarket`. What you will find instead:

- **Contract and handler, no node class.** Most node directories in `omnimarket` (`src/omnimarket/nodes/`) have a `contract.yaml`, a `handlers/` package and a `models/` package, and no node class at all.
- **A node class that is a thin shell over the handler.** Some `omnimarket` nodes add a `node.py` whose class only points at the contract:

  ```python
  class NodeAgentMessageEffect(HandlerAgentMessage):
      """Effect node: send and read agent messages on the one declared topic."""

      contract_path = Path(__file__).with_name("contract.yaml")
  ```

  (`src/omnimarket/nodes/node_agent_message_effect/node.py`)
- **A direct subclass of an archetype class.** Most `omnibase_infra` nodes and some `omnimarket` nodes subclass `NodeEffect`, `NodeCompute`, `NodeReducer` or `NodeOrchestrator` directly, for example `class NodeApiFixtureRecordEffect(NodeEffect)` in `src/omnibase_infra/nodes/node_api_fixture_record_effect/node.py`. The `CLAUDE.md` of `omnibase_infra` tells contributors to write such a node as a class that extends the base class and holds no custom logic.
- **The scaffold's stub.** `onex new node` writes a node file `node_<name>_<archetype>.py` holding a plain class with no base class and one method that raises `NotImplementedError`. The method is named for the archetype (`compute`, `apply_effect`, `reduce_state`, `orchestrate`) because `omnibase_core`'s pattern checker flags generic function names such as `process`, `run` and `execute`.

## Guidance for new work

- Put the logic in a handler class with `handle(self, request: ModelX) -> ModelY`, and declare the node in `contract.yaml`. The [handler authoring guide](../guides/handler-authoring-guide.md) walks through it.
- Start from `onex new node`, which writes no base class. In a repository whose guidance file asks for a node class, such as `omnibase_infra`, follow it and keep the class free of logic.
- The [repository map](repository-map-and-runtime-concepts.md) calls legacy plugin-style base classes migration debt and says not to subclass them for new work.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Handler architecture](onex-handler-architecture.md)
- [Node purity guarantees](onex-node-purity-guarantees.md)
- [Mixin architecture](onex-mixin-architecture.md)
- [Container types](onex-container-types.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
