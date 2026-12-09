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

ONEX builds a capability from three pieces: a **contract**, a **node** and a **handler**. The node is one of four archetypes — EFFECT, COMPUTE, REDUCER or ORCHESTRATOR — and the archetype decides what the node is allowed to produce. This page explains the three pieces, the four archetypes, how a message travels through a node, and where each part lives in the source. The [repository map and runtime concepts](repository-map-and-runtime-concepts.md) page is the short statement of the same model; this page goes one level deeper.

## The three pieces

- **Contract** — a `contract.yaml` file in the node's directory. It declares the node: its archetype, the handler that serves it, and the topics it subscribes to and publishes on. Behaviour is declared in the contract, not hard-coded: a handler does not write topic names into its code, does not use a transport its contract does not declare, and is listed in the contract's handler routing.
- **Node** — a thin declarative shell of one of the four archetypes. It holds no business logic.
- **Handler** — the class that owns the logic. Its entry point is `handle(self, request: ModelX) -> ModelY`: one typed request model in, one typed response model out. The [handler architecture](onex-handler-architecture.md) page covers it in detail.

Some existing nodes do not yet follow the contract and node rules; each of those exceptions is held by a ratchet, a check that lets the number of exceptions fall and never rise. Some existing code does not yet follow the handler shape.

`onex new node` (in `omnibase_core`, `src/omnibase_core/cli/cli_new.py`) writes all three for a new node: the contract, a node stub, and a handler with its request and response models.

## The four archetypes

| Archetype | What it is for | May produce |
|---|---|---|
| **EFFECT** | Touching the outside world: network, storage, message queues, files | Events |
| **COMPUTE** | Pure, deterministic transformation with no I/O | A typed result |
| **REDUCER** | Folding events into state | Projections |
| **ORCHESTRATOR** | Coordinating a multi-step workflow | Events and intents |

An **event** is a fact published on the bus. An **intent** is a typed request that some side effect should happen, carried out elsewhere. A **projection** is a read model: state kept so that it can be read.

The "may produce" column is enforced by `ModelHandlerOutput` (`omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`), the dispatch layer's output model. It carries `events`, `intents`, `projections` and `result`, and its validator rejects any combination the archetype does not allow each time one is built. For example, a reducer output that carries intents raises a `ModelOnexError` whose message begins:

```text
REDUCER cannot emit intents[] (pure fold - projections[] only).
```

A handler of the canonical shape that returns its own typed model instead is classified by the runtime; step 4 below says how.

The archetype also says how a node behaves:

- **COMPUTE and REDUCER are pure.** They perform no I/O, and the same input gives the same output. A reducer folds state from events.
- **Side effects belong in EFFECT nodes** and nowhere else.
- **An ORCHESTRATOR coordinates.** The work is done by the nodes it triggers; the orchestrator does not hold business logic of its own.

Some existing code does not yet follow these rules.

## How a message moves through a node

1. **The contract declares the topics** the node subscribes to and publishes on. Node code does not name topics. Topics carry no environment prefix; `omnibase_infra` states that "Environment prefixes (dev., prod., etc.) must NOT appear on the wire" (`src/omnibase_infra/topics/__init__.py`). The form of a topic name is in the [node archetypes reference](../reference/onex-node-archetypes.md#topic-names).
2. **The runtime receives a message and picks the handler.** The handler is bound in the contract: the `handler` block names `module`, `class` and `input_model`, and the `handler_routing` block names a `default_handler` (`module:ClassName`) or a list of routing entries. Routing strategies are `operation_match`, `payload_type_match` and `topic_pattern` (`EnumHandlerRoutingStrategy`).
3. **The runtime owns the envelope.** It validates the message payload into the handler's request model and calls the handler with that model. A handler of the canonical shape never sees the event envelope. The bus runtime in `omnibase_infra` calls `handle_async` when the handler class declares one, and `handle` otherwise.
4. **The runtime classifies what a handler of the canonical shape returns.** In `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` maps the return value onto the dispatch result:
   - a returned `ModelHandlerOutput` is taken apart into its events, intents and projections, and its `result` (a `ModelIntent` becomes an intent, any other model an event);
   - for a node whose contract `node_type` begins with `REDUCER` (in any case) and that declares no `state_io` block, a returned typed model, or a sequence of them, becomes projections, unless the returned model is one the contract's `published_events` declares as an event;
   - for any other node, a COMPUTE node included, a returned typed model is published as an event, and a sequence of models fans out into several events.

Because the handler is a plain class with a typed request and a typed response, it can be tested by constructing a request model and calling `handle`, with no bus and no broker. `handle` stays the test and standalone entry point even where a class also declares `handle_async`.

## Where it lives

- The scaffold (`onex new node`): `omnibase_core`, `src/omnibase_core/cli/cli_new.py`.
- The output constraints (`ModelHandlerOutput`): `omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`.
- The handler-shape rules: `omnibase_core`, `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`.
- The runtime wiring and result classification: `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`.
- Product nodes: `omnimarket`, `src/omnimarket/nodes/`.

## Related

- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Handler architecture](onex-handler-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Pure FSM reducer pattern](onex-pure-fsm-reducer-pattern.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
- [Node types (node-building guide)](../guides/onex-node-building-02-node-types.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
