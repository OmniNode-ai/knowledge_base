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

This guide pairs each mixin in `omnibase_core` with the subcontract that configures it, where one exists, and says how real each pairing is in code. It is a reference for developers who read or maintain nodes built on the archetype base classes. [Mixin Architecture](../architecture/onex-mixin-architecture.md) explains where mixins sit in the architecture and why new nodes do not use them.

## Quick reference

| | Mixin | Subcontract |
|---|---|---|
| Is | A Python class that adds methods and state to a node class | A Pydantic model that describes configuration |
| Package | `omnibase_core.mixins` | `omnibase_core.models.contracts.subcontracts` |
| File name | `mixin_<name>.py`, class `Mixin<Name>` | `model_<name>_subcontract.py`, class `Model<Name>Subcontract` |
| Reaches a node by | Inheritance, usually through an archetype base class | A field on a contract model, an attribute, or a method argument |
| Count | 40 classes in the package, plus `MixinNodeDispatch` in `omnibase_core.runtime.mixin_node_dispatch` | 30 classes |

A mixin and a subcontract with matching names are not automatically connected. A mixin reads a subcontract only if its code takes one as an argument or reads it from the contract. In `omnibase_core`, only four mixins do that.

## Pairs connected in code

| Mixin | Subcontract | How they connect | Contract field |
|---|---|---|---|
| `MixinFSMExecution` | `ModelFSMSubcontract` | `execute_fsm_transition(fsm_contract, trigger, context)`, `validate_fsm_contract(fsm_contract)`, `reset_fsm_state(fsm_contract)` and `is_terminal_state(fsm_contract)` take the subcontract. `NodeReducer` loads it from `contract.state_machine` when it is constructed. | `state_machine` (alias `state_transitions`) on `ModelContractReducer` |
| `MixinHandlerRouting` | `ModelHandlerRoutingSubcontract` | `_init_handler_routing(handler_routing, ...)` builds the routing table that `route_to_handlers` uses | `handler_routing` on every contract (`ModelContractBase`) |
| `MixinComputeExecution` | `ModelComputeSubcontract` | `execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` and `validate_compute_contract(contract)` | none; passed as an argument |
| `MixinEffectExecution` (through `NodeEffect`) | `ModelEffectSubcontract` | `NodeEffect.process()` reads the node's `effect_subcontract` attribute | none; the attribute is set after construction |

The FSM subcontract's YAML fields are `state_machine_name`, `state_machine_version`, `initial_state`, `terminal_states`, `error_states`, `states` (each with `state_name`, `state_type`, `description`, `is_terminal`, ...) and `transitions` (each with `transition_name`, `from_state`, `to_state`, `trigger`, `conditions`, `actions`, ...). The subcontract has no `is_initial`, `is_error` or `event_trigger` keys. The initial and error states are named by `initial_state` and `error_states`, and a transition fires on its `trigger`. [Subcontract Architecture](../architecture/onex-subcontract-architecture.md) shows a real FSM.

## Pairs by name only

These pairs share a name, and for five of them the catalog file `mixins/mixin_metadata.yaml` records the pairing in a `subcontract_model:` entry. The mixin's code does not read the subcontract. Each mixin is configured through its own constructor or method arguments.

| Mixin | Subcontract | Contract field | How the mixin is actually configured |
|---|---|---|---|
| `MixinCaching` | `ModelCachingSubcontract` | `caching` on compute, effect and reducer contracts; nothing in `omnibase_core` reads it | Constructor keywords `backend` (a `ProtocolCacheBackend` for the L2 cache), `default_ttl_seconds`, `max_consecutive_failures`. Methods: `generate_cache_key`, `get_cached`, `set_cached(cache_key, value, ttl_seconds=None)`, `invalidate_cache`, `clear_cache`, `get_cache_stats`. |
| `MixinWorkflowExecution` | `ModelWorkflowCoordinationSubcontract` | `workflow_coordination` on `ModelContractReducer`, although the subcontract's own `applicable_node_types` default is `["ORCHESTRATOR"]`. The orchestrator contract's `workflow_coordination` is a different model, `ModelWorkflowConfig`. | `execute_workflow_from_contract(workflow_definition: ModelWorkflowDefinition, workflow_steps, workflow_id, execution_mode=None)` |
| `MixinHealthCheck` | `ModelHealthCheckSubcontract` | none | Override `get_health_checks()` to return check callables. Methods: `health_check`, `health_check_async`, `get_health_status`, `get_health_report`, `check_dependency_health(dependency_name, check_func)`. |
| `MixinMetrics` | `ModelMetricsSubcontract` | none | `set_metrics_backend(backend)`. Methods: `record_metric(metric_name, value, tags=None)`, `increment_counter`, `record_histogram`, `push_metrics`, `get_metrics`, `reset_metrics`. |
| `MixinDiscoveryResponder` | `ModelDiscoverySubcontract` (catalog) | none | `start_discovery_responder(event_bus, node_identity, response_throttle=1.0)`, `stop_discovery_responder`, `get_discovery_capabilities`, `get_discovery_stats` |
| `MixinNodeIntrospection` | `ModelIntrospectionSubcontract` (catalog) | none | Class methods such as `get_node_name`, `get_node_version`, `get_input_state_class`, `get_output_state_class`. See [Introspection Subcontract](onex-introspection-subcontract.md). |
| `MixinEventHandler` | `ModelEventHandlingSubcontract` (catalog) | none | `start_async_event_handlers`, `cleanup_event_handlers` |
| `MixinNodeLifecycle` | `ModelLifecycleSubcontract` (catalog) | none | `emit_node_start`, `emit_node_success`, `emit_node_failure`, `cleanup_lifecycle_resources` |
| `MixinToolExecution` | `ModelToolExecutionSubcontract` (catalog) | none | `handle_tool_execution_request_event`, `get_execution_event_patterns`, `process` |

The subcontract models in this table are real and validate their own fields. You can construct one in code and pass its values to the mixin yourself. No library code does that for you.

## Mixins with no subcontract

The other mixins have no subcontract model: `MixinCanonicalYAMLSerializer`, `MixinCLIHandler`, `MixinContractMetadata`, `MixinContractPublisher`, `MixinContractStateReducer`, `MixinDebugDiscoveryLogging`, `MixinDiscovery`, `MixinEventBus`, `MixinEventDrivenNode`, `MixinFailFast`, `MixinHashComputation`, `MixinIntrospectFromContract`, `MixinIntrospectionPublisher`, `MixinLazyEvaluation`, `MixinLazyValue`, `MixinNodeExecutor`, `MixinNodeIdFromContract`, `MixinNodeService`, `MixinNodeSetup`, `MixinNodeTypeValidator`, `MixinRequestResponseIntrospection`, `MixinSensitiveFieldRedaction`, `MixinSerializable`, `MixinServiceRegistry`, `MixinTraceCapture`, `MixinTruncationValidation` and `MixinYAMLSerialization`. `MixinEventBus` has no subcontract of its own, but the `event_bus` contract field (`ModelEventBusSubcontract`) is read by the runtime host to wire topics.

## Subcontracts with no mixin

`ModelRetrySubcontract`, `ModelCircuitBreakerSubcontract`, `ModelLoggingSubcontract`, `ModelSecuritySubcontract`, `ModelSerializationSubcontract` and `ModelValidationSubcontract` exist as models. The catalog has matching entries (`MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization`, `MixinValidation`), but there is no Python class with any of those names. For circuit breaking on an effect node, `NodeEffect.get_circuit_breaker(operation_id)` returns a `ModelCircuitBreaker` (`omnibase_core.models.configuration.model_circuit_breaker`), and the effect subcontract carries `default_circuit_breaker` and `default_retry_policy`.

The remaining subcontracts serve other parts of the platform rather than a mixin:

- `ModelEventTypeSubcontract`, `ModelRoutingSubcontract`, `ModelAggregationSubcontract` and `ModelStateManagementSubcontract` are contract fields.
- `ModelContextIntegritySubcontract` is a field of the handler contract.
- `ModelValidatorSubcontract` is the contract of validator checks.
- `ModelObservabilitySubcontract`, `ModelConfigurationSubcontract`, `ModelDbOwnershipSubcontract` and `ModelChainScenarioSubcontract` have no field on the archetype contracts.

## Node types

Each archetype base class already includes the mixins it needs: `NodeReducer` has `MixinFSMExecution`, `NodeCompute` has `MixinHandlerRouting`, and `NodeEffect` and `NodeOrchestrator` have `MixinHandlerRouting` and `MixinNodeDispatch` plus `MixinEffectExecution` or `MixinWorkflowExecution`. Do not list one of these again in a subclass. Nothing restricts which other mixins a node class may add. On the contract side, the compute and effect contract models refuse `state_management` and `aggregation`, and the compute contract also refuses `state_transitions`.

## Limits

- Only the four pairs in "Pairs connected in code" are wired. For every other pair, a subcontract in a contract or in code changes nothing unless your own code reads it.
- `omnibase_core` records a plan to convert each mixin into a handler in `mixins/mixin_capability_mapping.yaml`. See [Mixin YAML Schema](onex-mixin-development-02-mixin-yaml-schema.md).

## Related pages

- [Mixin Architecture](../architecture/onex-mixin-architecture.md)
- [Subcontract Architecture](../architecture/onex-subcontract-architecture.md)
- [Mixin Integration](onex-mixin-development-04-mixin-integration.md)
- [Mixin Classification](../architecture/onex-mixin-classification.md)
- [Four-Node Architecture](../architecture/onex-four-node-architecture.md)
