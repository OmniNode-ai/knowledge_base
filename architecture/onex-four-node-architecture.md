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

ONEX builds every capability from three pieces: a **contract**, a **node** and a **handler**. The node is one of four archetypes — EFFECT, COMPUTE, REDUCER or ORCHESTRATOR — and the archetype decides what the node is allowed to produce. This page explains the four archetypes, how a message travels through a node, and where each part lives in the source.

## The three pieces

- **Contract** — a `contract.yaml` file in the node's directory. It names the node, its archetype, its request and response models, the handler class, and the bus topics it subscribes to and publishes on. Behaviour is declared here, not hard-coded.
- **Node** — a thin declarative shell around the contract. It holds no business logic.
- **Handler** — the class that owns the logic. Its one entry point is `handle(self, request: ModelX) -> ModelY`: one typed request model in, one typed response model out. The [handler architecture](onex-handler-architecture.md) page covers it in detail.

## The four archetypes

| Archetype | What it is for | May produce |
|---|---|---|
| **EFFECT** | Touching the outside world: network, storage, message queues, files | Events |
| **COMPUTE** | Pure, deterministic transformation with no I/O | A typed result |
| **REDUCER** | Folding events into state | Projections (materialised read models) |
| **ORCHESTRATOR** | Coordinating a multi-step workflow | Events and intents |

If a compute node needs to emit events, it is the wrong archetype; make it an effect.

## How a message moves through a node

1. **The contract declares the topics** the node subscribes to and publishes on. Topics carry no environment prefix; `omnibase_infra` states that "Environment prefixes (dev., prod., etc.) must NOT appear on the wire" (`src/omnibase_infra/topics/__init__.py`).
2. **The runtime receives a message and picks the handler.** The handler is bound in the contract: the `handler` block names `module`, `class` and `input_model`, and the `handler_routing` block names a `default_handler` (`module:ClassName`) or a list of routing entries. Routing strategies are `operation_match`, `payload_type_match` and `topic_pattern` (`EnumHandlerRoutingStrategy`).
3. **The runtime calls the handler.** It builds a typed request from the incoming message and calls `handle`.
4. **The runtime classifies what `handle` returns.** In `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` maps the return value onto the dispatch result.
5. **The runtime publishes** each event to the topic the contract resolves for it.

Because the handler is only `handle(request) -> response`, it can be tested by constructing a request model and calling the method, with no bus and no broker.

## Where it lives

- The scaffold (`onex new node`): `omnibase_core`, `src/omnibase_core/cli/cli_new.py`.
- The output constraints (`ModelHandlerOutput`): `omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`.
- The runtime wiring and result classification: `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`.
- Product nodes: `omnimarket`, `src/omnimarket/nodes/`.

## Current limits

- In `omnibase_core`, the older base class `NodeReducer` has its own output model, `ModelReducerOutput`, which still carries an `intents` tuple; when you write a handler, follow the handler-level rule that a reducer produces projections only.
- In `omnibase_infra`, handlers that still declare an envelope-shaped signature keep receiving an envelope; that is the older shape.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Handler architecture](onex-handler-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Pure FSM reducer pattern](onex-pure-fsm-reducer-pattern.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
- [Node types (node-building guide)](../guides/onex-node-building-02-node-types.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
