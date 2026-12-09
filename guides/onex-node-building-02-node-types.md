---
type: guide
status: current
date: "2026-09-02"
title: "Node Types"
topics:
  - omnibase-core
  - node
  - building
  - types
refs: []
summary: "Introduces the four fundamental ONEX node types and the handler delegation pattern, where thin node shells leave business logic to handlers. Details each node type's allowed and forbidden outputs, with a decision matrix, flowchart, and service wrapper guidance. For readers learning which node type to use."
---

# Node Types

**Prerequisites**: [What is a Node?](onex-node-building-01-what-is-a-node.md)
**Next**: [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md)

## Overview

ONEX has four node types, called archetypes: **EFFECT**, **COMPUTE**, **REDUCER** and **ORCHESTRATOR**. Each one is for one kind of work, and each is allowed to produce only certain kinds of output. Choosing the right one is the first design decision for any new node, because the choice decides what the node may do.

## The same shape for all four

Whatever its type, a node is three things in one directory:

- a **contract** (`contract.yaml`) that declares the node: its type, its request and response models, its handler and its topics;
- a **handler** class that holds all the logic, with one entry point, `handle(self, request: ModelX) -> ModelY`;
- the **models**: the typed request and response, one Pydantic model per file.

The handler never sees the transport. The runtime receives a message from the bus, validates it into the request model, calls `handle`, and publishes what comes back to the topic the contract declares. So a handler is tested by constructing a request and calling `handle`; no broker is involved.

The scaffold creates this shape for any of the four types:

```bash
onex new node my-thing --type effect        # or compute, reducer, orchestrator
```

It writes `contract.yaml`, a stub `node_my_thing_effect.py`, `handlers/handler_my_thing.py` and the two models under `src/<package>/nodes/my_thing/`, plus an empty `__init__.py` in each directory. The [handler authoring guide](handler-authoring-guide.md) shows how to install the `onex` command and fill these in.

The node type appears in the contract twice. For an effect node the scaffold writes:

```yaml
node_type: EFFECT_GENERIC
descriptor:
  node_archetype: effect
  purity: impure
  idempotent: false
```

## What each type may produce

| Type | Purpose | `ModelHandlerOutput` allows |
|---|---|---|
| EFFECT | Talk to the outside world | Events |
| COMPUTE | Transform data, with no I/O | A typed result |
| REDUCER | Fold events into state | Projections |
| ORCHESTRATOR | Coordinate several steps | Events and intents |

An **event** is a fact published on the bus. An **intent** is a typed request that some side effect should happen, to be carried out elsewhere. A **projection** is a read model: state kept so that it can be read.

`ModelHandlerOutput` in `omnibase_core` enforces the table when one is built. It rejects, for example, a reducer output that carries intents, with a `ModelOnexError` whose message begins `REDUCER cannot emit intents[] (pure fold - projections[] only).` When a handler simply returns its typed response model, the runtime in `omnibase_infra` classifies it by the contract's `node_type`: for a reducer the return is treated as projections (unless the contract lists that model under `published_events`), and for any other node, a compute node included, it is published as an event.

## EFFECT: talk to the outside world

Use an effect node for anything that reads or writes outside the process: a database, an HTTP API, a file, a message queue. Side effects belong here and nowhere else.

The handler may be `async` when it awaits I/O. From `omnimarket` (`src/omnimarket/nodes/node_agent_message_effect/handlers/handler_agent_message.py`):

```python
    async def handle(
        self, request: ModelAgentMessageRequest
    ) -> ModelAgentMessageResult:
```

Give the handler its clients through its constructor, so a test can pass a fake one. Tutorial: [EFFECT Node Tutorial](onex-node-building-04-effect-node-tutorial.md).

## COMPUTE: transform data

Use a compute node for a pure function: validation, scoring, rendering, a calculation. Same input, same output, no I/O. If a compute node seems to need to publish an event, it is an effect node.

From `omnimarket` (`src/omnimarket/nodes/node_adr_draft_generation_compute/handlers/handler_adr_generation.py`):

```python
class HandlerADRGeneration:
    """Render ADR markdown from a ModelDecisionExtraction. Pure, deterministic, no I/O."""

    def handle(self, request: ModelADRGenerationRequest) -> ModelADRGenerationResult:
```

Its tests call `HandlerADRGeneration().handle(request)` directly. Tutorial: [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md).

## REDUCER: fold events into state

Use a reducer to keep state: take the current state and one event, return the new state. Reducers are pure: they never perform I/O. The runtime treats what they return as a projection, unless the contract lists the returned model under `published_events`.

When the states and transitions form a state machine, declare the machine in the contract under `state_machine` (an FSM subcontract, `ModelFSMSubcontract`, with `states`, `initial_state`, `transitions` and more) rather than in Python. From `omnimarket` (`src/omnimarket/nodes/node_andon_stop_reducer/handlers/handler_andon_stop.py`):

```python
    def handle(self, request: ModelStopFoldRequest) -> ModelStopFoldResult:
        return fold_stop_event(request.stop, request.event, self._fsm, self._config)
```

Tutorial: [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md). Background: [Pure FSM reducer pattern](../architecture/onex-pure-fsm-reducer-pattern.md).

## ORCHESTRATOR: coordinate steps

Use an orchestrator when one request needs several steps in order or in parallel. Its job is to coordinate, not to hold business logic; the work is done by the nodes it triggers. A workflow can be declared in the contract under `workflow_coordination.workflow_definition`, with an `execution_graph` of steps and `coordination_rules`.

From `omnimarket` (`src/omnimarket/nodes/node_adr_canary_orchestrator/handlers/handler_canary_orchestrator.py`):

```python
    async def handle(self, request: ModelCanaryCommandPayload) -> ModelCanaryReport:
```

Tutorial: [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md).

## Choosing a type

```text
Does the node read or write anything outside the process? ─── yes ──▶ EFFECT
  (database, API, file, queue)
        │ no
Does it keep state across events? ────────────────────────── yes ──▶ REDUCER
        │ no
Does it coordinate several other steps? ──────────────────── yes ──▶ ORCHESTRATOR
        │ no
It transforms input into output ──────────────────────────────────▶ COMPUTE
```

| Question | EFFECT | COMPUTE | REDUCER | ORCHESTRATOR |
|---|---|---|---|---|
| Talks to external systems? | Yes | No | No | Through other nodes |
| Deterministic? | Not necessarily | Yes | Yes | Not necessarily |
| Produces projections? | No | No | Yes | No |
| Scaffold `purity` | `impure` | `pure` | `pure` | `impure` |

## How the types work together

Nodes are connected through topics rather than direct calls: one node publishes to a topic its contract declares, and another node's contract subscribes to it. In `omnimarket`, the contract of `node_adr_canary_orchestrator` subscribes to `onex.cmd.omnimarket.adr-canary-requested.v1`, publishes `onex.cmd.omnimarket.adr-draft-generation-start.v1` and other commands, and publishes `onex.evt.omnimarket.adr-canary-completed.v1` when the run is done. `node_adr_draft_generation_compute`, the compute node shown above, subscribes to the draft-generation command.

Because the wiring is in the contracts, each node can be built and tested on its own. The [patterns catalog](onex-node-building-07-patterns-catalog.md) shows more combinations.

## Older material

You will find nodes and older pages that subclass `NodeEffect`, `NodeCompute`, `NodeReducer` or `NodeOrchestrator`, or handlers that take an event envelope and return `ModelHandlerOutput`. Those classes still exist in `omnibase_core`, but the scaffold does not use them and handlers that take an envelope are the older shape; do not copy that shape for new handlers. The [node class hierarchy](../architecture/onex-node-class-hierarchy.md) explains them.

## Related

- [Node-building overview](onex-node-building-overview.md)
- [Handler authoring guide](handler-authoring-guide.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
- [Handler architecture](../architecture/onex-handler-architecture.md)
- [Node purity guarantees](../architecture/onex-node-purity-guarantees.md)
