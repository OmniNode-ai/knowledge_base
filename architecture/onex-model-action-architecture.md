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

In ONEX an orchestrator coordinates a workflow, and other nodes do the work. An action is a request for one piece of that work, written down as data, and `ModelAction` is the class that carries it.

The class is a Pydantic model in `omnibase_core`. The orchestrator returns the actions in `ModelOrchestratorOutput.actions_emitted` (`list[ModelAction]`). `NodeOrchestrator`'s documentation forbids it to write to external systems during `process()`, publishing to a message queue included; emitting actions through `actions_emitted` is the allowed path, and the target nodes do the I/O.

For the node archetypes themselves (orchestrator, compute, effect, reducer) see [ONEX Four-Node Architecture](onex-four-node-architecture.md). The reducer-side counterpart of an action, a declared side effect, is described in [ModelIntent Architecture](onex-model-intent-architecture.md). For how leases are meant to work, see [Lease Management Pattern](onex-lease-management-pattern.md).

## How it works

1. **The payload.** `payload` must satisfy `ProtocolActionPayload`, a runtime-checkable protocol whose only requirement is a read-only string `kind` used for routing. A plain dict has no `kind` and fails validation. The usual way to build one is a subclass of `ModelActionPayloadBase`, which derives `kind` from its `action_type.name`. The package `omnibase_core.models.orchestrator.payloads` exports the ready-made payloads (`ModelDataActionPayload`, `ModelTransformationActionPayload`, `ModelLifecycleActionPayload`, `ModelValidationActionPayload`, `ModelCustomActionPayload` and others) and a factory, `create_action_payload(action_type, semantic_action=None, **kwargs)`.
2. **The action type.** `EnumActionType` is the one in `omnibase_core.enums.enum_workflow_execution`; that is the enum `model_action.py` imports for this field. `omnibase_core.enums.enum_orchestrator_types` defines a second class with the same name and the same five members; use the `enum_workflow_execution` one when you build an action.
3. **Validation.** The model is frozen and rejects unknown fields (`frozen=True`, `extra="forbid"`). To change an action, make a copy: `action.model_copy(update={"retry_count": action.retry_count + 1})`. An action that lists its own `action_id` in `dependencies` is rejected with a `ModelOnexError` whose code is `ORCHESTRATOR_SEMANTIC_CYCLE_DETECTED`.
4. **Actions built from a workflow.** When the workflow executor builds an action for a workflow step, the step's `step_type` picks the action type and target: `compute` becomes `COMPUTE` and `NodeCompute`, `effect` becomes `EFFECT` and `NodeEffect`, `reducer` becomes `REDUCE` and `NodeReducer`, `orchestrator` becomes `ORCHESTRATE` and `NodeOrchestrator`; anything else becomes `CUSTOM` and `NodeCustom`.

## Where it lives

- Repository `omnibase_core`.
- The ready-made payloads: `omnibase_core.models.orchestrator.payloads`.
- The workflow executor: `omnibase_core/utils/util_workflow_executor.py`.

## Current limits

- **omnibase_core and omnibase_infra: lease and epoch are carried, not checked.** Both fields are required, so every action has them, but no code in `omnibase_core` or `omnibase_infra` reads an action's `lease_id` or `epoch` to accept or refuse it, and the workflow executor gives each action its own new lease id with epoch 0.
- **omnibase_core: timeouts are not enforced at action level.** The field's own description says so: `timeout_ms` is copied from workflow steps and FSM transitions but not enforced when the action runs.
- **omnibase_core: retries.** `retry_count` records a number; the model itself retries nothing.
