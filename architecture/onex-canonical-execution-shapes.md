---
type: architecture
status: accepted
date: "2026-09-02"
title: "ONEX Canonical Execution Shapes"
topics:
  - omnibase-core
  - canonical
  - execution
  - shapes
refs: []
summary: "Defines the canonical execution shapes for the ONEX Four-Node Architecture, which enforces unidirectional data flow across the four node types. Lists allowed and forbidden patterns, explains why the constraints matter, and gives a decision matrix and enforcement notes. For anyone designing components that must follow these shapes."
---

# ONEX Canonical Execution Shapes

## What an execution shape is

An **execution shape** is one allowed pairing of a message category with the kind of node that may receive it. The shapes answer one question when you design a flow: *if I put this kind of message on a topic, which kind of node is allowed to consume it?* What a node may send back out is a second, separate rule, enforced on the handler's output model. Both rules are described below.

## How it works

1. **The message category comes from the topic.** `EnumMessageCategory` has three categories: `EVENT` (a past-tense, immutable fact), `COMMAND` (an imperative action) and `INTENT` (goal-oriented). `EnumMessageCategory.from_topic(topic)` infers the category from a topic name by looking for `evt` or `events`, `cmd` or `commands`, or `intent` or `intents` as a whole dot-separated segment, so `onex.evt.platform.node-introspection.v1` is an event topic and `onex.intent.platform.runtime-tick.v1` is an intent topic.
2. **The receiving node has a kind.** `EnumNodeKind` (`src/omnibase_core/enums/enum_node_kind.py`) has the members `EFFECT`, `COMPUTE`, `REDUCER`, `ORCHESTRATOR` and `RUNTIME_HOST`. The archetypes are described in [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md) and [ONEX Four-Node Architecture](onex-four-node-architecture.md).
3. **A shape pairs the two.** `EnumExecutionShape` in `omnibase_core` lists these shapes:

   | Shape | Message in | Target node kind | What the target does with it |
   |---|---|---|---|
   | `EVENT_TO_ORCHESTRATOR` | EVENT | orchestrator | Starts or advances a workflow in response to a fact |
   | `EVENT_TO_REDUCER` | EVENT | reducer | Folds the fact into state |
   | `INTENT_TO_EFFECT` | INTENT | effect | Performs the requested external action |
   | `COMMAND_TO_ORCHESTRATOR` | COMMAND | orchestrator | Runs a multi-step workflow on request |
   | `COMMAND_TO_EFFECT` | COMMAND | effect | Performs a single external action on request |

4. **You can check a pairing in code.** `ModelExecutionShapeValidation.validate_shape` (in `omnibase_core.models.validation`) answers the question for any category and node kind, and returns a frozen result with `is_allowed`, `matched_shape` and a `rationale` string:

   ```python
   from omnibase_core.enums import EnumMessageCategory, EnumNodeKind
   from omnibase_core.models.validation import ModelExecutionShapeValidation

   ok = ModelExecutionShapeValidation.validate_shape(
       EnumMessageCategory.EVENT,
       EnumNodeKind.ORCHESTRATOR,
   )
   assert ok.is_allowed
   assert ok.matched_shape.value == "event_to_orchestrator"

   bad = ModelExecutionShapeValidation.validate_shape(
       EnumMessageCategory.COMMAND,
       EnumNodeKind.REDUCER,
   )
   assert not bad.is_allowed
   assert "No canonical shape" in bad.rationale
   ```

5. **The output is checked against the node kind.** A handler returns a `ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`). Its model validator, `validate_node_kind_constraints`, rejects an output that breaks the table below by raising `ModelOnexError` with error code `CONTRACT_VIOLATION`, and it runs when the output is built:

   | Node kind | `events` | `intents` | `projections` | `result` |
   |---|---|---|---|---|
   | ORCHESTRATOR | allowed | allowed | forbidden | forbidden |
   | EFFECT | allowed | forbidden | forbidden | forbidden |
   | REDUCER | forbidden | forbidden | allowed | forbidden |
   | COMPUTE | forbidden | forbidden | forbidden | required |

   The error texts say why, for example `REDUCER cannot emit intents[] (pure fold - projections[] only). Reducers are pure functions that update state, not request side effects.`

Put together, a flow has one direction of travel:

```text
event or command ──> ORCHESTRATOR ──emits──> events + intents
                                                 │
                         intent ─────────────────┘──> EFFECT ──emits──> events
                                                                         │
                         event ──────────────────────────────────────────┘──> REDUCER ──emits──> projections
```

A reducer folds events into state and returns the new state as a projection (a read-optimised view of that state). A compute node transforms a typed input into a typed result with no side effects.

Node registration in `omnibase_infra` is a working example of the first step. The registration orchestrator's contract (`src/omnibase_infra/nodes/node_registration_orchestrator/contract.yaml`) subscribes to `onex.evt.platform.node-introspection.v1` and lists `onex.evt.platform.node-registration-result.v1` and `onex.evt.platform.node-registration-rejected.v1` among its publish topics. Its introspection handler (`handlers/handler_node_introspected.py`) returns a `ModelHandlerOutput` with `node_kind` ORCHESTRATOR carrying the events and intents of its registration decision, and empty `projections` and no `result`. [Execution Shape Examples](onex-execution-shape-examples.md) shows one real node per shape.

## Where it lives

All of this is in `omnibase_core`: the shape check in `omnibase_core.models.validation`, and the output rules in `src/omnibase_core/models/dispatch/model_handler_output.py`.

## Current limits

- In `omnibase_core`, no shape targets a compute node: `validate_shape` returns "not allowed" for any category sent to `COMPUTE`.
- `omnibase_core` has two reducer surfaces that say different things about intents: a reducer's `ModelHandlerOutput` may return projections only, while `NodeReducer.process()` (`src/omnibase_core/nodes/node_reducer.py`) returns a `ModelReducerOutput` whose `intents` field is a tuple of `ModelIntent`. The second is covered in [Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md).

## Related documentation

- [Execution Shape Examples](onex-execution-shape-examples.md): one worked example per shape
- [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md): the archetypes and the canonical handler shape
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [ModelIntent Architecture](onex-model-intent-architecture.md) and [ModelAction Architecture](onex-model-action-architecture.md)
- [Node Purity Guarantees](onex-node-purity-guarantees.md)
- [Registration Workflow](registration-workflow.md) and [ADR-0033](../adrs/ADR-0033-registration-trigger-architecture.md)
