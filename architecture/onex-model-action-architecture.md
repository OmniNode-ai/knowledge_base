---
type: architecture
status: accepted
date: "2026-09-02"
title: "ModelAction Architecture"
topics:
  - omnibase-core
  - model
  - action
  - architecture
refs: []
---

# ModelAction Architecture

> **See Also**: [ONEX Terminology](../reference/onex-terminology.md) for canonical definitions. This document expands on the **Action** concept from the terminology reference.

## What a ModelAction is

`ModelAction` is the command an orchestrator hands to another node. An orchestrator in ONEX coordinates a workflow: it decides which step runs next and in what order, but it does no I/O itself. Instead of calling a compute node or writing to a database, it builds a `ModelAction` that says what kind of work is wanted, which node type should do it, and with what input, and returns that action as data. Whatever runs the orchestrator then delivers the action to the target node.

The class is a Pydantic model in `omnibase_core`:

```python
from omnibase_core.models.orchestrator.model_action import ModelAction
```

Import it from its own module. The package `omnibase_core.models.orchestrator` also exports a name `ModelAction`, but that is a different, simpler class (`type`, `payload`, `timestamp`; defined in `omnibase_core/models/infrastructure/model_protocol_action.py`), not the model this page describes.

For the node archetypes themselves (orchestrator, compute, effect, reducer) see [ONEX Four-Node Architecture](onex-four-node-architecture.md). The reducer-side counterpart of an action, a declared side effect, is described in [ModelIntent Architecture](onex-model-intent-architecture.md).

## Fields

| Field | Type | Required | Default and limits |
|---|---|---|---|
| `action_id` | `UUID` | no | new `uuid4()` |
| `action_type` | `EnumActionType` | yes | `COMPUTE`, `EFFECT`, `REDUCE`, `ORCHESTRATE` or `CUSTOM` |
| `target_node_type` | `str` | yes | 1 to 100 characters |
| `payload` | `ProtocolActionPayload` | yes | a typed payload object, never a dict |
| `dependencies` | `list[UUID]` | no | empty list; ids of actions that must finish first |
| `priority` | `int` | no | 1, range 1 to 10, higher is more urgent |
| `timeout_ms` | `int` | no | 30000, range 100 to 300000 |
| `lease_id` | `UUID` | yes | no default |
| `epoch` | `int` | yes | no default, must be 0 or more |
| `retry_count` | `int` | no | 0, range 0 to 10 |
| `metadata` | `ModelActionMetadata` | no | an empty `ModelActionMetadata()` |
| `created_at` | `datetime` | no | `datetime.now(UTC)` |

`EnumActionType` is the one in `omnibase_core.enums.enum_workflow_execution`; that is the enum `model_action.py` imports for this field. `omnibase_core.enums.enum_orchestrator_types` defines a second class with the same name and the same five members; use the `enum_workflow_execution` one when you build an action.

`metadata` is a structured model (`omnibase_core.models.core.model_action_metadata.ModelActionMetadata`), not a free dictionary. Among its fields are `action_id`, `action_name`, `correlation_id`, `parent_correlation_id`, `session_id`, `trust_score`, `security_context`, `parameters`, `status` and `timeout_seconds`. Free-form key-value data goes in `parameters`.

## Validation rules

- The model is frozen and rejects unknown fields (`frozen=True`, `extra="forbid"`). To change an action, make a copy: `action.model_copy(update={"retry_count": action.retry_count + 1})`. The freeze is shallow: the contents of a list such as `dependencies` can still be changed in place.
- An action that lists its own `action_id` in `dependencies` is rejected with a `ModelOnexError` whose code is `ORCHESTRATOR_SEMANTIC_CYCLE_DETECTED`.
- A `UserWarning` is raised, but the action is still built, when `(retry_count + 1) * timeout_ms` exceeds 600000 ms.
- A `UserWarning` is also raised when the payload is a `ModelActionPayloadBase` subclass that is not among the recommended payload types for the action's `action_type` (see `get_recommended_payloads_for_action_type`).
- `created_at` is always stored as a UTC-aware datetime. A naive datetime is taken to be UTC; a datetime in another zone is converted to UTC.

## Payloads

`payload` must satisfy `ProtocolActionPayload`, a runtime-checkable protocol whose only requirement is a read-only string `kind` used for routing. A plain dict has no `kind` and fails validation. The usual way to build one is a subclass of `ModelActionPayloadBase`, which derives `kind` from its `action_type.name`. The package `omnibase_core.models.orchestrator.payloads` exports the ready-made payloads (`ModelDataActionPayload`, `ModelTransformationActionPayload`, `ModelLifecycleActionPayload`, `ModelValidationActionPayload`, `ModelCustomActionPayload` and others) and a factory, `create_action_payload(action_type, semantic_action=None, **kwargs)`.

This is the example from the model's own docstring, with the imports completed:

```python
from uuid import uuid4

from omnibase_core.enums.enum_workflow_execution import EnumActionType
from omnibase_core.models.core.model_node_action_type import ModelNodeActionType
from omnibase_core.models.core.model_predefined_categories import OPERATION
from omnibase_core.models.orchestrator.model_action import ModelAction
from omnibase_core.models.orchestrator.payloads import ModelDataActionPayload

action = ModelAction(
    action_type=EnumActionType.EFFECT,
    target_node_type="NodeEffect",
    payload=ModelDataActionPayload(
        action_type=ModelNodeActionType(
            name="read",
            category=OPERATION,
            display_name="Read Data",
            description="Read data from storage",
        ),
    ),
    lease_id=uuid4(),
    epoch=1,
    priority=5,
)
```

## Where actions come from

Most actions are not written by hand. A contract-driven orchestrator declares its workflow as steps in YAML, and the workflow executor in `omnibase_core/utils/util_workflow_executor.py` (`execute_workflow(workflow_definition, workflow_steps, workflow_id, execution_mode=None)`) turns each step into one `ModelAction`:

1. The step's `step_type` picks the action type and target: `compute` becomes `COMPUTE` and `NodeCompute`, `effect` becomes `EFFECT` and `NodeEffect`, `reducer` becomes `REDUCE` and `NodeReducer`, `orchestrator` becomes `ORCHESTRATE` and `NodeOrchestrator`; anything else becomes `CUSTOM` and `NodeCustom`.
2. The payload comes from `create_action_payload`, with the workflow id, step id and step name in its metadata.
3. The step's priority, which may be up to 1000, is clamped to the action range: `min(step.priority, 10)`, or 1 when the step has none.
4. The step's `depends_on` step ids are translated into the action ids of those steps.
5. `timeout_ms` and `retry_count` are copied from the step. `metadata` carries the step's `correlation_id`, and its `parameters` hold the step name and the correlation id.
6. `lease_id` is set to a fresh `uuid4()` and `epoch` to `0` for every action.

The orchestrator returns the actions in `ModelOrchestratorOutput.actions_emitted` (`list[ModelAction]`). `NodeOrchestrator`'s documentation forbids it to write to external systems during `process()`, publishing to a message queue included; emitting actions through `actions_emitted` is the allowed path, and the target nodes do the I/O.

## What you can rely on, and the current limits

- **Shape and validation.** The field types, ranges, the self-dependency check and the immutability above are enforced by the model.
- **Lease and epoch are carried, not checked.** Both fields are required, so every action has them, but no code in `omnibase_core` or `omnibase_infra` reads an action's `lease_id` or `epoch` to accept or refuse it, and the workflow executor gives each action its own new lease id with epoch 0. Do not build on single-writer protection from these two fields. See [Lease Management Pattern](onex-lease-management-pattern.md) for what exists instead.
- **Timeouts are not enforced at action level.** The field's own description says so: `timeout_ms` is copied from workflow steps and FSM transitions but not enforced when the action runs. The compute pipeline timeout, `ModelComputeSubcontract.pipeline_timeout_ms`, is enforced.
- **Retries.** `retry_count` records a number; the model itself retries nothing.
