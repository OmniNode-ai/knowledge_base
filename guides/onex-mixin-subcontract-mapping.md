---
type: guide
status: current
date: "2026-09-02"
title: "Mixin-Subcontract Mapping Guide"
topics:
  - omnibase-core
  - mixin
  - subcontract
  - mapping
refs: []
---

# Mixin-Subcontract Mapping Guide

This guide pairs each mixin in `omnibase_core` with the subcontract that configures it, where one exists, and says how real each pairing is in code. It is a reference for developers who read or maintain nodes built on the archetype base classes. For where mixins sit in the architecture, see [Mixin Architecture](../architecture/onex-mixin-architecture.md).

## Quick reference

| | Mixin | Subcontract |
|---|---|---|
| Is | A Python class that adds methods and state to a node class | A Pydantic model that describes configuration |
| Package | `omnibase_core.mixins` | `omnibase_core.models.contracts.subcontracts` |
| Reaches a node by | Inheritance, usually through an archetype base class | A field on a contract model, an attribute, or a method argument |

A mixin and a subcontract with matching names are not automatically connected. A mixin reads a subcontract only if its code takes one as an argument or reads it from the contract. In `omnibase_core`, only four mixins do that: `MixinFSMExecution`, `MixinHandlerRouting`, `MixinComputeExecution` and `MixinEffectExecution`.

## Pairs connected in code

| Mixin | Subcontract | How they connect | Contract field |
|---|---|---|---|
| `MixinFSMExecution` | `ModelFSMSubcontract` | `execute_fsm_transition(fsm_contract, trigger, context)`, `validate_fsm_contract(fsm_contract)`, `reset_fsm_state(fsm_contract)` and `is_terminal_state(fsm_contract)` take the subcontract. `NodeReducer` loads it from `contract.state_machine` when it is constructed. | `state_machine` (alias `state_transitions`) on `ModelContractReducer` |
| `MixinHandlerRouting` | `ModelHandlerRoutingSubcontract` | `_init_handler_routing(handler_routing, ...)` builds the routing table that `route_to_handlers` uses | `handler_routing` on every contract (`ModelContractBase`) |
| `MixinComputeExecution` | `ModelComputeSubcontract` | `execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` and `validate_compute_contract(contract)` | none; passed as an argument |

The fourth, `MixinEffectExecution`, reaches a node through `NodeEffect`, whose `effect_subcontract` attribute holds a `ModelEffectSubcontract`; see [Effect Subcontracts](onex-effect-subcontracts.md).

The FSM subcontract has no `is_initial`, `is_error` or `event_trigger` keys. The initial and error states are named by `initial_state` and `error_states`, and a transition fires on its `trigger`.

## Pairs by name only

These pairs share a name, and for five of them the catalog file `mixins/mixin_metadata.yaml` records the pairing in a `subcontract_model:` entry. The mixin's code does not read the subcontract. Each mixin is configured through its own constructor or method arguments.

| Mixin | Subcontract |
|---|---|
| `MixinCaching` | `ModelCachingSubcontract` |
| `MixinWorkflowExecution` | `ModelWorkflowCoordinationSubcontract` |
| `MixinHealthCheck` | `ModelHealthCheckSubcontract` |
| `MixinMetrics` | `ModelMetricsSubcontract` |
| `MixinDiscoveryResponder` | `ModelDiscoverySubcontract` (catalog) |
| `MixinNodeIntrospection` | `ModelIntrospectionSubcontract` (catalog); see [Introspection Subcontract](onex-introspection-subcontract.md) |
| `MixinEventHandler` | `ModelEventHandlingSubcontract` (catalog) |
| `MixinNodeLifecycle` | `ModelLifecycleSubcontract` (catalog) |
| `MixinToolExecution` | `ModelToolExecutionSubcontract` (catalog) |

## Node types

Each archetype base class already includes the mixins it needs: `NodeReducer` has `MixinFSMExecution`, `NodeCompute` has `MixinHandlerRouting`, and `NodeEffect` and `NodeOrchestrator` have `MixinHandlerRouting` and `MixinNodeDispatch` plus `MixinEffectExecution` or `MixinWorkflowExecution`. Do not list one of these again in a subclass.

## Current limits

- In `omnibase_core`, only the four pairs connected in code are wired. For every other pair, a subcontract in a contract or in code changes nothing unless your own code reads it.
- In `omnibase_core`, nothing restricts which other mixins a node class may add.
- In `omnibase_core`, `ModelRetrySubcontract`, `ModelCircuitBreakerSubcontract`, `ModelLoggingSubcontract`, `ModelSecuritySubcontract`, `ModelSerializationSubcontract` and `ModelValidationSubcontract` exist as models, and the catalog has matching entries, but there is no Python class named `MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` or `MixinValidation`.
- `omnibase_core` records a plan to convert each mixin into a handler in `mixins/mixin_capability_mapping.yaml`. See [Mixin YAML Schema](onex-mixin-development-02-mixin-yaml-schema.md).

## Related pages

- [Mixin Architecture](../architecture/onex-mixin-architecture.md)
- [Subcontract Architecture](../architecture/onex-subcontract-architecture.md)
- [Mixin Integration](onex-mixin-development-04-mixin-integration.md)
- [Mixin Classification](../architecture/onex-mixin-classification.md)
- [Four-Node Architecture](../architecture/onex-four-node-architecture.md)
