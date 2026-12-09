---
type: architecture
status: accepted
date: "2026-09-02"
title: "ONEX Mixin Architecture"
topics:
  - omnibase-core
  - mixin
  - architecture
refs: []
---


# ONEX Mixin Architecture

This page explains what a mixin is in `omnibase_core`, how mixins reach a node, how they relate to subcontracts, and what a developer can rely on. Read it together with [Repository map and runtime concepts](repository-map-and-runtime-concepts.md), which sets out the architecture that mixins sit underneath.

## What a mixin is

The ONEX architecture has three building blocks: a **contract** (a YAML file that declares a node's identity, routing, topics and parameters), a **node** (a thin shell of one of four archetypes: EFFECT, COMPUTE, REDUCER or ORCHESTRATOR) and a **handler** (the class that holds the logic, with the shape `handle(self, request: ModelX) -> ModelY`).

A mixin is not one of those building blocks. It is a Python class that adds methods and state to a node class, and the four archetype base classes are built from mixins. A subcontract is a different thing: a Pydantic model that describes one piece of configuration, such as a state machine. You need this page when you read or maintain code that subclasses the archetype base classes.

## How it works

1. **You subclass an archetype base class.** Each base class in `src/omnibase_core/nodes/` is `NodeCoreBase` (from `omnibase_core.infrastructure.node_core_base`) plus a fixed set of mixins:
   - `NodeEffect`: `MixinEffectExecution`, `MixinHandlerRouting`, `MixinNodeDispatch`
   - `NodeCompute`: `MixinHandlerRouting`
   - `NodeReducer`: `MixinFSMExecution`
   - `NodeOrchestrator`: `MixinWorkflowExecution`, `MixinHandlerRouting`, `MixinNodeDispatch`

   `omnibase_core.nodes` also defines four ready-made service wrappers, `ModelServiceEffect`, `ModelServiceCompute`, `ModelServiceReducer` and `ModelServiceOrchestrator`, that add the service mixins such as `MixinHealthCheck` and `MixinMetrics`.
2. **You construct it with a container.** Every base class takes one constructor argument, `container: ModelONEXContainer`, the dependency-injection container.
3. **The contract supplies the configuration.** The contract models in `omnibase_core.models.contracts` (`ModelContractBase` and the four archetype models) set `extra="forbid"`, so a contract key the model does not declare fails validation. A subcontract enters a contract only through a field the model declares by name. For example, `ModelContractReducer` declares `state_machine` (a `ModelFSMSubcontract`) and `caching` (a `ModelCachingSubcontract`).
4. **The mixin uses the subcontract.** When a `NodeReducer` is constructed, if the node has a `contract` with a `state_machine`, the reducer keeps it as `fsm_contract` and calls `initialize_fsm_state`; without one, FSM capability is inactive. Some mixin methods take the subcontract as an argument, for example `MixinFSMExecution.execute_fsm_transition(fsm_contract: ModelFSMSubcontract, trigger: str, context)` and `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)`.

A node can need no code of its own. The reducer `NodeChainVerifyReducer` in `omnibase_infra` (`src/omnibase_infra/nodes/node_chain_verify_reducer/node.py`) subclasses `NodeReducer` and adds nothing: its FSM comes from the `state_machine` block of its `contract.yaml`, and its logic lives in the node's `handlers/` package.

[Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md) goes through each mixin and subcontract pairing, and [Subcontract Architecture](onex-subcontract-architecture.md) describes the subcontract package.

## Where it lives

All of this is in the `omnibase_core` repository:

- `src/omnibase_core/mixins/` (`omnibase_core.mixins`): the mixin classes. The same directory holds `mixin_capability_mapping.yaml`, which records a plan that maps each mixin to the handler it is to become; `scripts/mixin_dependency_graph.py` reads that file.
- `src/omnibase_core/nodes/` (`omnibase_core.nodes`): the archetype base classes and the service wrappers.

Subcontracts live in `omnibase_core.models.contracts.subcontracts` (`src/omnibase_core/models/contracts/subcontracts/`).

## Current limits

- In `omnibase_core`, nothing validates which mixins a node class combines; combining them is ordinary Python multiple inheritance, and the method resolution order decides conflicts.
- In `omnibase_core`, no YAML format defines a mixin's behaviour and no loader for one exists; a mixin is its Python class.
- In `omnibase_core`, most subcontract models set `extra="ignore"`, so a misspelled key inside a subcontract block is dropped without an error.
- In `omnibase_core`, six entries in the mixin catalog `src/omnibase_core/mixins/mixin_metadata.yaml` (`MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` and `MixinValidation`) describe mixins that have no Python class.

## Related pages

- [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md)
- [Subcontract Architecture](onex-subcontract-architecture.md)
- [Mixin Classification](onex-mixin-classification.md)
- [Mixin Development Overview](../guides/onex-mixin-development-overview.md)
- [Mixin Integration](../guides/onex-mixin-development-04-mixin-integration.md)
- [Four-Node Architecture](onex-four-node-architecture.md)
