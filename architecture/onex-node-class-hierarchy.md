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

`omnibase_core` ships a set of Python base classes for nodes: an abstract root, one class per archetype, and four "service" wrappers that add mixins. The classes below are still in the source and still run existing nodes, so you need to recognise them when you read code. For new work, put the logic in a handler class with `handle(self, request: ModelX) -> ModelY`, and declare the node in `contract.yaml`; the [handler authoring guide](../guides/handler-authoring-guide.md) walks through it.

## The classes

```text
NodeCoreBase                                  (abstract root)
├── NodeCompute       ── ModelServiceCompute
├── NodeEffect        ── ModelServiceEffect
├── NodeReducer       ── ModelServiceReducer
└── NodeOrchestrator  ── ModelServiceOrchestrator
```

1. **`NodeCoreBase`** (`omnibase_core.infrastructure.node_core_base`) is an abstract base class.
2. **The four archetype classes** sit on it, one per archetype. `NodeEffect` runs the operations, retry policies and circuit breakers of an effect subcontract (`ModelEffectSubcontract`); `NodeReducer` runs the state machine of an FSM subcontract; `NodeOrchestrator` runs a workflow definition.
3. **The four `ModelService*` wrappers** combine an archetype class with a service mixin and a fixed set of feature mixins. They are importable from `omnibase_core.nodes.node_service_<archetype>` or together from `omnibase_core.infrastructure.infra_bases`.

## How you meet them in code

- **A node class that is a thin shell over the handler.** Some `omnimarket` nodes add a `node.py` whose class only points at the contract:

  ```python
  class NodeAgentMessageEffect(HandlerAgentMessage):
      """Effect node: send and read agent messages on the one declared topic."""

      contract_path = Path(__file__).with_name("contract.yaml")
  ```

  (`src/omnimarket/nodes/node_agent_message_effect/node.py`)
- **The scaffold's stub.** `onex new node` writes a node file `node_<name>_<archetype>.py` holding a plain class with no base class and one method that raises `NotImplementedError`.

## Where it lives

- The archetype classes: `omnibase_core`, modules `omnibase_core.nodes.node_compute`, `omnibase_core.nodes.node_effect`, `omnibase_core.nodes.node_reducer` and `omnibase_core.nodes.node_orchestrator`.
- The abstract root: `omnibase_core`, module `omnibase_core.infrastructure.node_core_base`.

## Current limits

- In `omnibase_core`, `NodeCoreBase` is not exported from `omnibase_core.nodes`; import it from its own module.
- In `omnibase_core`, `NodeReducer`'s output model, `ModelReducerOutput`, still carries an `intents` tuple, while the handler-level rule is that a reducer produces projections only.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Handler architecture](onex-handler-architecture.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Node purity guarantees](onex-node-purity-guarantees.md)
- [Mixin architecture](onex-mixin-architecture.md)
- [Container types](onex-container-types.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
