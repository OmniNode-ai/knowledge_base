---
type: guide
status: current
date: "2026-09-02"
title: "Mixin Integration Guide"
topics:
  - omnibase-core
  - mixin
  - development
  - integration
refs: []
---

# Mixin Integration Guide

This guide shows how a node gets mixin behaviour and subcontract configuration in `omnibase_core`, and how to check that the configuration is valid. It assumes you have read [Mixin Architecture](../architecture/onex-mixin-architecture.md), which explains the difference between a mixin (a Python class) and a subcontract (a Pydantic configuration model).

## Before you start: do you need a mixin?

For a new node, usually not. The architecture's building blocks are a contract, a thin node and a handler that holds the logic ([Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md)). The scaffold (`onex new node <name> --type <type>`, walked through in [Your first node](omnibase-core-first-node.md)) writes a node class with no base class and no mixins. It binds the handler through `handler_routing.default_handler` in `contract.yaml`. The archetype base classes and their mixins are migration debt, and new work does not subclass them.

The rest of this guide applies when you work on a node that does subclass `NodeEffect`, `NodeCompute`, `NodeReducer`, `NodeOrchestrator` or one of their service wrappers, as many `omnibase_infra` nodes do.

## Step 1: Pick the base class that already carries the mixins

Mixin behaviour reaches a node through inheritance. The base classes in `omnibase_core.nodes` already include the mixins each archetype needs:

| Base class | Mixins it brings |
|---|---|
| `NodeEffect` | `MixinEffectExecution`, `MixinHandlerRouting`, `MixinNodeDispatch` |
| `NodeCompute` | `MixinHandlerRouting` |
| `NodeReducer` | `MixinFSMExecution` |
| `NodeOrchestrator` | `MixinWorkflowExecution`, `MixinHandlerRouting`, `MixinNodeDispatch` |
| `ModelServiceEffect` | `NodeEffect` plus `MixinNodeService`, `MixinHealthCheck`, `MixinEventBus`, `MixinMetrics` |
| `ModelServiceCompute` | `NodeCompute` plus `MixinNodeService`, `MixinHealthCheck`, `MixinCaching`, `MixinMetrics` |
| `ModelServiceReducer` | `NodeReducer` plus `MixinNodeService`, `MixinHealthCheck`, `MixinCaching`, `MixinMetrics` |
| `ModelServiceOrchestrator` | `NodeOrchestrator` plus `MixinNodeService`, `MixinHealthCheck`, `MixinEventBus`, `MixinMetrics` |

Every one of them takes a single constructor argument, `container: ModelONEXContainer`, and exposes `async process(...)` as its entry point. Do not add a mixin that the base class already includes. For example, `NodeReducer` already inherits `MixinFSMExecution`.

Adding a further mixin is plain Python multiple inheritance. No code checks which mixins a class combines, so check the method resolution order yourself: `ModelServiceEffect` and `ModelServiceOrchestrator` already carry a `# type: ignore[misc]` for method-signature conflicts between their mixins.

## Step 2: Put configuration in a field the contract model declares

The archetype contract models (`ModelContractEffect`, `ModelContractCompute`, `ModelContractReducer`, `ModelContractOrchestrator` in `omnibase_core.models.contracts`) define what a node contract may contain. They set `extra="forbid"`, so configuration goes only under a key the model declares:

| Contract | Subcontract keys |
|---|---|
| All archetypes | `event_bus`, `handler_routing` |
| Compute | `event_type`, `caching` |
| Effect | `event_type`, `caching`, `routing` |
| Reducer | `state_machine` (or its alias `state_transitions`), `event_type`, `aggregation`, `state_management`, `caching`, `workflow_coordination` |
| Orchestrator | none (`workflow_coordination` here is a `ModelWorkflowConfig`, not a subcontract) |

A node contract has no `subcontracts:` list of file references. The archetype contract models reject that key, and nothing reads an `integration_field`.

Contract identity uses `name`, `node_type` (an `EnumNodeType` member such as `REDUCER_GENERIC`) and a structured `contract_version` (`{major, minor, patch}`). This is the start of a real reducer contract from `omnibase_infra` (`src/omnibase_infra/nodes/node_chain_verify_reducer/contract.yaml`):

```yaml
name: "node_chain_verify_reducer"
node_type: "REDUCER_GENERIC"
contract_version:
  major: 1
  minor: 0
  patch: 1
node_version: "1.0.1"
```

Its `state_machine:` block follows, with `state_machine_name`, `initial_state`, `states` and `transitions`. Field names for each subcontract are in [Subcontract Architecture](../architecture/onex-subcontract-architecture.md). Most subcontract models set `extra="ignore"`, so a misspelled key inside a block is dropped without an error. Copy field names from the model file.

Some subcontracts have no contract field at all, among them `ModelHealthCheckSubcontract`, `ModelMetricsSubcontract`, `ModelRetrySubcontract`, `ModelCircuitBreakerSubcontract`, `ModelDiscoverySubcontract` and `ModelEventHandlingSubcontract`. You can build them in code, but no node contract carries them and no mixin reads them for you.

## Step 3: Validate the contract

The compute, effect and reducer contract models each have a `from_yaml(cls, yaml_content: str)` class method:

```python
from omnibase_core.models.contracts.model_contract_reducer import ModelContractReducer

contract = ModelContractReducer.from_yaml(yaml_text)
fsm = contract.state_machine  # ModelFSMSubcontract or None
```

An unknown top-level key or a missing required field is rejected, and `from_yaml` raises `ModelOnexError`. The compute and effect models also run `ModelSubcontractConstraintValidator`, which refuses `state_management`, `aggregation` and `state_transitions` on a compute contract, and `state_management` and `aggregation` on an effect contract.

For whole directories, `omnibase_core.cli.cli_commands` defines `onex validate [DIRECTORIES] [--strict] [--quiet]`. [Your first node](omnibase-core-first-node.md) shows it in use.

## Step 4: Use the behaviour at run time

Each mixin adds its own methods. These signatures are taken from `src/omnibase_core/mixins/`:

| Mixin | Methods |
|---|---|
| `MixinFSMExecution` | `async execute_fsm_transition(fsm_contract: ModelFSMSubcontract, trigger: str, context)`, `async validate_fsm_contract(fsm_contract)`, `get_current_fsm_state()`, `get_fsm_state_history()`, `initialize_fsm_state(...)`, `reset_fsm_state(fsm_contract)`, `is_terminal_state(fsm_contract)` |
| `MixinCaching` | `generate_cache_key(data)`, `async get_cached(cache_key)`, `async set_cached(cache_key, value, ttl_seconds=None)`, `async invalidate_cache(cache_key)`, `async clear_cache()`, `get_cache_stats()` |
| `MixinHealthCheck` | `get_health_checks()` (override it to return your check callables), `health_check()`, `async health_check_async()`, `get_health_status()`, `async get_health_report()`, `check_dependency_health(dependency_name, check_func)` |
| `MixinMetrics` | `record_metric(metric_name, value, tags=None)`, `increment_counter(...)`, `record_histogram(...)`, `push_metrics()`, `get_metrics()`, `reset_metrics()`, `set_metrics_backend(backend)` |
| `MixinWorkflowExecution` | `async execute_workflow_from_contract(workflow_definition, workflow_steps, workflow_id, execution_mode=None)`, `async validate_workflow_contract(...)`, `get_workflow_execution_order(...)`, `update_workflow_state(...)` |
| `MixinHandlerRouting` | `route_to_handlers(...)`, `validate_handler_routing()`, `get_routing_table()` |

How each archetype picks up its subcontract:

- **Reducer.** When `NodeReducer` is constructed, if the node has a `contract` with a `state_machine`, it keeps it as `self.fsm_contract` and initializes the FSM state. Otherwise FSM capability is inactive. A reducer whose behaviour lives entirely in the contract needs no code in the node class. The `omnibase_infra` chain-verify reducer is exactly that: a `NodeReducer` subclass whose `__init__` only calls `super().__init__(container)`.
- **Effect.** `NodeEffect` reads `self.effect_subcontract` (a `ModelEffectSubcontract`), which you set after construction. `ModelContractEffect` has no field for it. `NodeEffect.get_circuit_breaker(operation_id: UUID)` returns the per-operation `ModelCircuitBreaker`, and the breaker states are `EnumCircuitBreakerState` (`omnibase_core.enums.enum_circuit_breaker_state`). See [Effect Subcontracts](onex-effect-subcontracts.md).
- **Compute.** `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` runs a declared pipeline.

## Step 5: Test

Every base class needs a container, so construct the node with a `ModelONEXContainer` (`omnibase_core.models.container.model_onex_container`), not with no arguments. Contract handling can be tested without a node: validate a YAML string with `from_yaml` and assert on the subcontract fields. For handler logic, which is where new logic belongs, construct the typed input model and call `handle()`.

## Limits

- No YAML mixin definition exists, and no loader resolves subcontract files referenced from a node contract.
- Mixin combinations are not validated.
- The node-type restrictions on subcontracts are enforced only for compute and effect contracts.
- Subcontract models with `extra="ignore"` accept wrong keys without an error.

## Next steps

- [Best Practices](onex-mixin-development-05-best-practices.md)
- [Mixin-Subcontract Mapping](onex-mixin-subcontract-mapping.md)
- [Node Building Overview](onex-node-building-overview.md)
- [Mixin Architecture](../architecture/onex-mixin-architecture.md)
