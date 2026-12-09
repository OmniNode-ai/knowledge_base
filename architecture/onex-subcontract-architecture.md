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

A **subcontract** is a Pydantic model that describes one piece of a node's configuration, such as its state machine, its event-bus topics, its caching or its retry policy. This page explains how a subcontract gets into a contract and how a node uses it. For mixins, the Python classes that some subcontracts configure, see [Mixin Architecture](onex-mixin-architecture.md). For the node contract as a whole, see [Contract System](onex-contract-system.md).

## How it works

1. **The contract model declares the fields.** `ModelContractBase` declares `event_bus` (a `ModelEventBusSubcontract`) and `handler_routing` (a `ModelHandlerRoutingSubcontract`), so every archetype contract has both. The compute, effect and reducer models declare more; for example, `ModelContractReducer` declares `state_machine`, a `ModelFSMSubcontract` that YAML may also write as `state_transitions`.
2. **Every subcontract field is optional.** These fields default to `None`, so a contract carries only the subcontracts it needs.
3. **Some subcontracts are passed in code instead.** A `ModelEffectSubcontract` is held in the `NodeEffect.effect_subcontract` attribute, and a `ModelComputeSubcontract` is the argument of `MixinComputeExecution.execute_contract_pipeline`.
4. **The node reads its subcontract at run time.** `NodeReducer` inherits `MixinFSMExecution`. When it is constructed, if the node's contract has a `state_machine`, it keeps it as `fsm_contract` and initializes the FSM state; otherwise FSM capability is inactive. `execute_fsm_transition(fsm_contract, trigger, context)` runs one transition.

[Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md) describes how reducers use an FSM.

## Current limits

- In `omnibase_core`, most subcontract models set `extra="ignore"`, so a misspelled key inside a subcontract block configures nothing and raises no error; only `ModelEffectSubcontract`, `ModelComputeSubcontract`, `ModelEventBusSubcontract`, `ModelWorkflowCoordinationSubcontract` and `ModelChainScenarioSubcontract` reject unknown keys.
- In `omnibase_core`, the `handler_routing` block written by the `onex new node` scaffold has no `version`, which `ModelHandlerRoutingSubcontract` requires.

## Related pages

- [Mixin Architecture](onex-mixin-architecture.md)
- [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md)
- [Contract System](onex-contract-system.md)
- [Effect Subcontracts](../guides/onex-effect-subcontracts.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
