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

ONEX nodes talk to each other only through messages on the event bus. An **execution shape** is one allowed pairing of a message category with the kind of node that may receive it. There are exactly five, and they are defined in one place: `EnumExecutionShape` in `omnibase_core` (`src/omnibase_core/enums/enum_execution_shape.py`). The same module defines the three message categories, `EnumMessageCategory`.

The shapes answer one question when you design a flow: *if I put this kind of message on a topic, which kind of node is allowed to consume it?* What a node may send back out is a second, separate rule, enforced on the handler's output model. Both rules are described below.

## The vocabulary

**Message categories** (`EnumMessageCategory`):

| Category | Meaning (from the enum's own descriptions) | Topic segment |
|---|---|---|
| `EVENT` | Something that happened (past-tense, immutable fact) | `evt` or `events` |
| `COMMAND` | A request to do something (imperative action) | `cmd` or `commands` |
| `INTENT` | A desire to achieve an outcome (goal-oriented) | `intent` or `intents` |

`EnumMessageCategory.from_topic(topic)` infers the category from a topic name by looking for one of those words as a whole dot-separated segment, so `onex.evt.platform.node-introspection.v1` is an event topic and `onex.intent.platform.runtime-tick.v1` is an intent topic.

**Node kinds** (`EnumNodeKind`, `src/omnibase_core/enums/enum_node_kind.py`): `EFFECT`, `COMPUTE`, `REDUCER`, `ORCHESTRATOR`, plus `RUNTIME_HOST`. The first four are the archetypes you write; the runtime host is the kind for infrastructure that manages node lifecycle, and no shape targets it. The archetypes are described in [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md) and [ONEX Four-Node Architecture](onex-four-node-architecture.md).

## The five shapes

| Shape (`EnumExecutionShape`) | Value | Message in | Target node kind | What the target does with it |
|---|---|---|---|---|
| `EVENT_TO_ORCHESTRATOR` | `event_to_orchestrator` | EVENT | orchestrator | Starts or advances a workflow in response to a fact |
| `EVENT_TO_REDUCER` | `event_to_reducer` | EVENT | reducer | Folds the fact into state |
| `INTENT_TO_EFFECT` | `intent_to_effect` | INTENT | effect | Performs the requested external action |
| `COMMAND_TO_ORCHESTRATOR` | `command_to_orchestrator` | COMMAND | orchestrator | Runs a multi-step workflow on request |
| `COMMAND_TO_EFFECT` | `command_to_effect` | COMMAND | effect | Performs a single external action on request |

The enum carries helpers for the mapping: `get_source_category(shape)`, `get_target_node_kind(shape)` (returns the lowercase node-kind string), `targets_coordinator`, `targets_effect`, `targets_reducer`, `get_shapes_for_category` and `get_shapes_for_target`.

Any pairing that is not in the table is not a shape. The most common one people reach for is sending a **command to a reducer**; it has no shape, because a reducer only folds facts that already happened. Send the command to an orchestrator or an effect, and let the resulting event reach the reducer.

### Checking a pairing in code

`ModelExecutionShapeValidation.validate_shape` (in `omnibase_core.models.validation`) answers the question for any category and node kind. It walks the five shapes and returns a frozen result with `is_allowed`, `matched_shape` and a `rationale` string:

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

## What each node kind may emit

The input rule above is half of the picture. The other half is enforced on the value a handler returns to the dispatch engine, `ModelHandlerOutput` (`src/omnibase_core/models/dispatch/model_handler_output.py`). A model validator, `validate_node_kind_constraints`, rejects any output that breaks these rules by raising `ModelOnexError` with error code `CONTRACT_VIOLATION`:

| Node kind | `events` | `intents` | `projections` | `result` |
|---|---|---|---|---|
| ORCHESTRATOR | allowed | allowed | forbidden | forbidden |
| EFFECT | allowed | forbidden | forbidden | forbidden |
| REDUCER | forbidden | forbidden | allowed | forbidden |
| COMPUTE | forbidden | forbidden | forbidden | required |

A compute result must also be "JSON-ledger-safe" (JSON primitives, lists, string-keyed dicts, or a Pydantic model); a compute handler with no result uses `for_void_compute`, which sets `allow_void_compute`. The four builders `for_orchestrator`, `for_effect`, `for_reducer` and `for_compute` only accept the fields their node kind may set, so a compute builder has no `events` parameter at all. The output fields are tuples, and every output carries `input_envelope_id` and `correlation_id` so the dispatch engine can trace cause and effect.

The error texts say why each rule exists, for example:

```text
REDUCER cannot emit intents[] (pure fold - projections[] only). Reducers are pure functions that update state, not request side effects.
ORCHESTRATOR cannot set result - use events[] and intents[] only. Only COMPUTE nodes return typed results.
```

## How the shapes compose into a flow

Put the two rules together and a flow has one direction of travel:

```text
event or command ──> ORCHESTRATOR ──emits──> events + intents
                                                 │
                         intent ─────────────────┘──> EFFECT ──emits──> events
                                                                         │
                         event ──────────────────────────────────────────┘──> REDUCER ──emits──> projections
```

- An **orchestrator** decides what should happen next. It publishes events and asks for side effects by emitting intents. Its output cannot carry projections or a result.
- An **effect** is the kind that performs external actions. It consumes an intent or a command, performs the action, and publishes events describing what happened. Its output cannot carry intents, projections or a result.
- A **reducer** folds events into state and returns the new state as a projection (a read-optimised view of that state).
- A **compute** node transforms a typed input into a typed result with no side effects.

Node registration in `omnibase_infra` is a working example of the first step. The registration orchestrator's contract (`src/omnibase_infra/nodes/node_registration_orchestrator/contract.yaml`) subscribes to `onex.evt.platform.node-introspection.v1` and lists `onex.evt.platform.node-registration-result.v1` and `onex.evt.platform.node-registration-rejected.v1` among its publish topics. Its introspection handler (`handlers/handler_node_introspected.py`) returns a `ModelHandlerOutput` with `node_kind` ORCHESTRATOR carrying the events and intents of its registration decision, and empty `projections` and no `result`. The full flow is described in [Registration Workflow](registration-workflow.md); the decision about what triggers registration is [ADR-0033](../adrs/ADR-0033-registration-trigger-architecture.md).

## Two layers that disagree about reducers

`omnibase_core` contains two reducer surfaces, and they say different things about intents. Know which one you are reading:

1. **The dispatch layer** (`ModelHandlerOutput`, above) is the rule for handlers that the dispatch engine invokes. Here a reducer may return projections only. The canonical concepts page agrees: a reducer produces projections, and an orchestrator produces events and intents.
2. **The contract-driven FSM reducer** (`NodeReducer`, `src/omnibase_core/nodes/node_reducer.py`) is a node base class that runs a state machine declared in the contract. Its `process()` returns a `ModelReducerOutput` whose `intents` field is a tuple of `ModelIntent`, built from the actions and persistence setting declared in the state machine. The `ModelIntent` docstring describes "the Reducer" as a pure function that "emits Intents".

A handler whose output is a `ModelHandlerOutput` must follow the dispatch layer: a reducer returns projections and an orchestrator emits intents. The FSM reducer is covered in [Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md).

## Other rules the code enforces

- **Workflow ordering.** An orchestrator's workflow steps are ordered by their dependencies. `omnibase_core`'s `validate_workflow_definition` (`src/omnibase_core/utils/util_workflow_executor.py`) returns the error `Workflow contains dependency cycles` for a workflow whose dependencies form a cycle.
- **Lease fields on actions.** `ModelAction` (`src/omnibase_core/models/orchestrator/model_action.py`), the unit of work an orchestrator issues, requires a `lease_id` ("Lease ID proving Orchestrator ownership") and an `epoch` ("Monotonically increasing version number", at least 0). `ModelIntent` carries optional `lease_id` and `epoch` fields. These are required or optional *fields*; core does not check a lease against an owner.
- **Purity of core's own nodes.** `omnibase_core` runs `scripts/check_node_purity.py` as a pre-push hook declared in its `.pre-commit-config.yaml`. It is an AST check over core's own `node_*.py` files under `nodes/` and `infrastructure/` that rejects networking, filesystem, subprocess and threading imports and calls, module-level `import logging`, class-level mutable data and caching decorators in compute and reducer nodes. See [Node Purity Guarantees](onex-node-purity-guarantees.md).

## What you can rely on, and the current limits

- The five shapes and their enum values are exported from `omnibase_core.enums`, and `ModelExecutionShapeValidation` from `omnibase_core.models.validation`.
- The output matrix is enforced at model construction, so a handler that breaks it fails as soon as it builds its output.
- **No shape targets a compute node.** `validate_shape` returns "not allowed" for any category sent to `COMPUTE`. The contract that `onex new node --type compute` scaffolds declares a command topic in `event_bus.subscribe_topics`, and so does the compute node used in the [COMPUTE Node Template](../guides/onex-compute-node-template.md), so the shape table describes orchestrators, reducers and effects, and a compute node's wiring is read from its own contract.
- The two reducer layers above are both present in `omnibase_core`, and their rules about intents differ.

## Related documentation

- [Execution Shape Examples](onex-execution-shape-examples.md): one worked example per shape
- [Repository Map and Runtime Concepts](repository-map-and-runtime-concepts.md): the archetypes and the canonical handler shape
- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- [ModelIntent Architecture](onex-model-intent-architecture.md) and [ModelAction Architecture](onex-model-action-architecture.md)
- [Node Purity Guarantees](onex-node-purity-guarantees.md)
- [Registration Workflow](registration-workflow.md) and [ADR-0033](../adrs/ADR-0033-registration-trigger-architecture.md)
