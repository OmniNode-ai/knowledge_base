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

The runtime receives a message from the bus, validates it into the request model, calls `handle`, and publishes what comes back to the topic the contract declares. So a handler is tested by constructing a request and calling `handle`; no broker is involved.

## Create a node of a given type

The [handler authoring guide](handler-authoring-guide.md) shows how to install the `onex` command and fill in the files it writes. The scaffold creates this shape for any of the four types:

```bash
onex new node my-thing --type effect        # or compute, reducer, orchestrator
```

The node type appears in the contract twice. For an effect node the scaffold writes:

```yaml
node_type: EFFECT_GENERIC
descriptor:
  node_archetype: effect
  purity: impure
  idempotent: false
```

## EFFECT: talk to the outside world

Use an effect node for anything that reads or writes outside the process: a database, an HTTP API, a file, a message queue.

The handler may be `async` when it awaits I/O. From `omnimarket` (`src/omnimarket/nodes/node_agent_message_effect/handlers/handler_agent_message.py`):

```python
    async def handle(
        self, request: ModelAgentMessageRequest
    ) -> ModelAgentMessageResult:
```

Tutorial: [EFFECT Node Tutorial](onex-node-building-04-effect-node-tutorial.md).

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

Use a reducer to keep state: take the current state and one event, return the new state. Reducers are pure: they never perform I/O.

When the states and transitions form a state machine, declare the machine in the contract under `state_machine` (an FSM subcontract, `ModelFSMSubcontract`, with `states`, `initial_state`, `transitions` and more) rather than in Python. From `omnimarket` (`src/omnimarket/nodes/node_andon_stop_reducer/handlers/handler_andon_stop.py`):

```python
    def handle(self, request: ModelStopFoldRequest) -> ModelStopFoldResult:
        return fold_stop_event(request.stop, request.event, self._fsm, self._config)
```

Tutorial: [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md). Background: [Pure FSM reducer pattern](../architecture/onex-pure-fsm-reducer-pattern.md).

## ORCHESTRATOR: coordinate steps

Use an orchestrator when one request needs several steps in order or in parallel. A workflow can be declared in the contract under `workflow_coordination.workflow_definition`, with an `execution_graph` of steps and `coordination_rules`.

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

To build one next, go to the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md).

## Related

- [Node-building overview](onex-node-building-overview.md)
- [Handler authoring guide](handler-authoring-guide.md)
- [Node archetypes reference](../reference/onex-node-archetypes.md)
- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
- [Handler architecture](../architecture/onex-handler-architecture.md)
- [Node class hierarchy](../architecture/onex-node-class-hierarchy.md)
- [Node purity guarantees](../architecture/onex-node-purity-guarantees.md)
- [Patterns catalog](onex-node-building-07-patterns-catalog.md)
