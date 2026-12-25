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

`omnibase_core` ships a set of Python base classes for nodes: an abstract root, one class per archetype, and four "service" wrappers that add mixins. This page describes those classes and the one rule that governs any node class: **a node is a thin declarative shell**. Its behaviour is declared in `contract.yaml`, its logic lives in a handler class with `handle(self, request: ModelX) -> ModelY`, and a node class, where a repository uses one, holds no logic of its own. Some existing nodes do not yet follow the contract and node-class rules; each of those exceptions is held by a ratchet, a check that lets the number of exceptions fall and never rise. Some existing code does not yet follow the handler shape.

## The classes

```text
NodeCoreBase                                  (abstract root)
├── NodeCompute       ── ModelServiceCompute
├── NodeEffect        ── ModelServiceEffect
├── NodeReducer       ── ModelServiceReducer
└── NodeOrchestrator  ── ModelServiceOrchestrator
```

1. **`NodeCoreBase`** (`omnibase_core.infrastructure.node_core_base`) is an abstract base class.
2. **The four archetype classes** sit on it, one per archetype. The effect, reducer and orchestrator classes describe themselves as building nodes "entirely from YAML contracts without custom Python code". `NodeEffect` runs the operations, retry policies and circuit breakers of an effect subcontract (`ModelEffectSubcontract`); `NodeReducer` runs the state machine of an FSM subcontract; `NodeOrchestrator` runs a workflow definition. `NodeCompute` is a "pure computation node for deterministic operations".
3. **The four `ModelService*` wrappers** combine an archetype class with a service mixin and a fixed set of feature mixins. They are importable from `omnibase_core.nodes.node_service_<archetype>` or together from `omnibase_core.infrastructure.infra_bases`.

## How you meet them in code

- **A node class that points at the contract.** Some `omnimarket` nodes add a `node.py` whose class only names its contract:

  ```python
  class NodeAgentMessageEffect(HandlerAgentMessage):
      """Effect node: send and read agent messages on the one declared topic."""

      contract_path = Path(__file__).with_name("contract.yaml")
  ```

  (`src/omnimarket/nodes/node_agent_message_effect/node.py`)
- **A class that extends an archetype class and adds nothing.** `omnibase_infra` asks for this form: its repository instructions (`CLAUDE.md`) say to define all behaviour in `contract.yaml` and that "`node.py` contains ONLY the class definition extending base - no custom logic".
- **The scaffold's stub.** `onex new node` writes a node file `node_<name>_<archetype>.py` holding a plain class with no base class and one method that raises `NotImplementedError`.

## Guidance for new work

Start from `onex new node`. It writes a contract, a handler and its models, and a node stub that uses none of these base classes. Put the logic in the handler, declare the behaviour in the contract, and keep any node class free of logic. The [handler authoring guide](../guides/handler-authoring-guide.md) walks through it.

## Where it lives

- The archetype classes: `omnibase_core`, modules `omnibase_core.nodes.node_compute`, `omnibase_core.nodes.node_effect`, `omnibase_core.nodes.node_reducer` and `omnibase_core.nodes.node_orchestrator`.
- The abstract root: `omnibase_core`, module `omnibase_core.infrastructure.node_core_base`. It is not exported from `omnibase_core.nodes`; import it from its own module.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Handler architecture](onex-handler-architecture.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Node purity guarantees](onex-node-purity-guarantees.md)
- [Mixin architecture](onex-mixin-architecture.md)
- [Container types](onex-container-types.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
