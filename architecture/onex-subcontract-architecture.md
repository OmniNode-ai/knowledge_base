---
type: architecture
status: accepted
date: "2026-09-02"
title: "ONEX Subcontract Package Architecture"
topics:
  - omnibase-core
  - subcontract
  - architecture
refs: []
summary: "Describes the ONEX Subcontract Package of specialized contract models for operations such as state machines, aggregation, routing, event handling, and discovery. Covers architectural principles, core and advanced subcontract patterns, testing, performance, and monitoring. For engineers designing or extending subcontracts within the Four-Node Architecture."
---

# ONEX Subcontract Package Architecture

A **subcontract** is a Pydantic model that describes one piece of a node's configuration, such as its state machine, its event-bus topics, its caching or its retry policy. This page explains how a subcontract gets into a contract, how a node uses it, and where the models live. For mixins, the Python classes that some subcontracts configure, see [Mixin Architecture](onex-mixin-architecture.md). For the node contract as a whole, see [Contract System](onex-contract-system.md).

## How it works

1. **The contract model declares the fields.** The contract models in `omnibase_core.models.contracts` set `extra="forbid"`, so a top-level key the model does not declare is rejected. `ModelContractBase` declares `event_bus` (a `ModelEventBusSubcontract`) and `handler_routing` (a `ModelHandlerRoutingSubcontract`), so every archetype contract has both. The compute, effect and reducer models declare more; for example, `ModelContractReducer` declares `state_machine`, a `ModelFSMSubcontract` that YAML may also write as `state_transitions`.
2. **Every subcontract field is optional.** These fields default to `None`, so a contract carries only the subcontracts it needs.
3. **Some subcontracts are passed in code instead.** A `ModelEffectSubcontract` is held in the `NodeEffect.effect_subcontract` attribute, and a `ModelComputeSubcontract` is the argument of `MixinComputeExecution.execute_contract_pipeline`.
4. **The node reads its subcontract at run time.** `NodeReducer` inherits `MixinFSMExecution`. When it is constructed, if the node's contract has a `state_machine`, it keeps it as `fsm_contract` and initializes the FSM state; otherwise FSM capability is inactive. `execute_fsm_transition(fsm_contract, trigger, context)` runs one transition. On a compute node, `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` runs a declared pipeline.

[Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md) describes how reducers use an FSM.

## Where it lives

All subcontract models are in the `omnibase_core` repository, package `omnibase_core.models.contracts.subcontracts` (`src/omnibase_core/models/contracts/subcontracts/`). Each subcontract has its own module, `model_<name>_subcontract.py`, and the package's `__init__.py` exports them lazily: names resolve on first access. The contract models that carry them are in `omnibase_core.models.contracts`.

## Current limits

- In `omnibase_core`, most subcontract models set `extra="ignore"`, so a misspelled key inside a subcontract block configures nothing and raises no error; only `ModelEffectSubcontract`, `ModelComputeSubcontract`, `ModelEventBusSubcontract`, `ModelWorkflowCoordinationSubcontract` and `ModelChainScenarioSubcontract` reject unknown keys.
- In `omnibase_core`, a subcontract with no field in any contract model is a model you build in code; nothing loads it from a node contract for you.
- In `omnibase_core`, the `handler_routing` block written by the `onex new node` scaffold has no `version`, which `ModelHandlerRoutingSubcontract` requires.

## Related pages

- [Mixin Architecture](onex-mixin-architecture.md)
- [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md)
- [Contract System](onex-contract-system.md)
- [Effect Subcontracts](../guides/onex-effect-subcontracts.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
