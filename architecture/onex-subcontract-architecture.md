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

A **subcontract** is a Pydantic model that describes one piece of a node's configuration, such as its state machine, its event-bus topics, its caching or its retry policy. This page explains where subcontracts live, how one gets into a node contract, how the node uses it at run time, and what to watch for. For mixins, the Python classes that some subcontracts configure, see [Mixin Architecture](onex-mixin-architecture.md). For the node contract as a whole, see [Contract System](onex-contract-system.md).

## Where subcontracts live

All subcontract models are in `omnibase_core`, package `omnibase_core.models.contracts.subcontracts` (`src/omnibase_core/models/contracts/subcontracts/`). The package's `__init__.py` exports them lazily: names resolve on first access. Each subcontract has its own module, `model_<name>_subcontract.py`. Supporting models sit in the same directory, for example `model_fsm_state_definition.py`, `model_route_definition.py` and `model_cache_key_strategy.py`. The FSM condition, action and operation models are in `omnibase_core.models.fsm`.

The package defines one `Model*Subcontract` class per module. The table groups them by how a node gets one.

| How it reaches a node | Subcontracts |
|---|---|
| A field on every node contract (`ModelContractBase`) | `ModelEventBusSubcontract` (`event_bus`), `ModelHandlerRoutingSubcontract` (`handler_routing`) |
| A field on one or more archetype contracts | `ModelFSMSubcontract`, `ModelEventTypeSubcontract`, `ModelCachingSubcontract`, `ModelRoutingSubcontract`, `ModelAggregationSubcontract`, `ModelStateManagementSubcontract`, `ModelWorkflowCoordinationSubcontract` (see the next section) |
| A field on the handler contract (`ModelHandlerContract`) | `ModelContextIntegritySubcontract` (`context_integrity`), plus `handler_routing` |
| Passed to a node or mixin in code | `ModelEffectSubcontract` (the `NodeEffect.effect_subcontract` attribute), `ModelComputeSubcontract` (argument of `MixinComputeExecution.execute_contract_pipeline`) |
| The `contract` field of validator check inputs | `ModelValidatorSubcontract` |
| No field in any contract model | `ModelHealthCheckSubcontract`, `ModelMetricsSubcontract`, `ModelDiscoverySubcontract`, `ModelIntrospectionSubcontract`, `ModelEventHandlingSubcontract`, `ModelLifecycleSubcontract`, `ModelToolExecutionSubcontract`, `ModelObservabilitySubcontract`, `ModelRetrySubcontract`, `ModelCircuitBreakerSubcontract`, `ModelConfigurationSubcontract`, `ModelSecuritySubcontract`, `ModelLoggingSubcontract`, `ModelSerializationSubcontract`, `ModelValidationSubcontract`, `ModelDbOwnershipSubcontract`, `ModelChainScenarioSubcontract` |

The last row needs a caveat. `ModelObservabilitySubcontract` is a field (`observability`) only of the older `ModelContractContent` model, not of the archetype contracts. `ModelChainScenarioSubcontract` describes what a node's golden-chain and error-chain tests are generated from; it is the one subcontract class that the package `__init__` does not export. `mixins/mixin_metadata.yaml` names the subcontract models for discovery, introspection, event handling, lifecycle and tool execution in its `subcontract_model:` entries, but none of those mixin classes reads the model.

## How a subcontract gets into a contract

The archetype contract models in `omnibase_core.models.contracts` define what a node contract may contain when it is validated through them. All of them set `extra="forbid"`, so a top-level key the model does not declare is rejected. These are the subcontract-typed fields each one declares:

| Contract model | Subcontract fields |
|---|---|
| `ModelContractBase` (all archetypes) | `event_bus: ModelEventBusSubcontract`, `handler_routing: ModelHandlerRoutingSubcontract` |
| `ModelContractCompute` | `event_type`, `caching` |
| `ModelContractEffect` | `event_type`, `caching`, `routing: ModelRoutingSubcontract` |
| `ModelContractReducer` | `state_machine: ModelFSMSubcontract` (YAML alias `state_transitions`), `event_type`, `aggregation`, `state_management`, `caching`, `workflow_coordination: ModelWorkflowCoordinationSubcontract` |
| `ModelContractOrchestrator` | none; its `workflow_coordination` field is a `ModelWorkflowConfig`, not a subcontract |

All of these fields are optional and default to `None`. A node contract has no generic `subcontracts:` list. The older `ModelContractContent` model has one (`subcontracts: list[ModelSubcontractReference]`, each item a `path` and an `integration_field`), but the archetype contract models reject it and no code reads `integration_field`.

The compute, effect and reducer contract models each have a `from_yaml(cls, yaml_content: str)` class method that validates a YAML string into the model and raises `ModelOnexError` when validation fails. The compute and effect models also call `ModelSubcontractConstraintValidator` (`omnibase_core.models.utils.model_subcontract_constraint_validator_class`), whose rule table forbids `state_management`, `aggregation` and `state_transitions` on a compute contract and `state_management` and `aggregation` on an effect contract. Those keys are refused anyway, because neither model declares such a field.

Among the `contract.yaml` files of `omnibase_infra` and `omnimarket`, a top-level `handler_routing` appears in most, `event_bus` in most of the `omnimarket` ones and in fewer than half of the `omnibase_infra` ones, and `state_machine` in the FSM-driven reducers. None has a top-level `caching`, `aggregation`, `state_management` or `subcontracts`.

Not every contract on disk is complete against these models. For example, the `handler_routing` block written by the `onex new node` scaffold has no `version`, which `ModelHandlerRoutingSubcontract` requires. Before you rely on model validation for a given contract, check which loader reads it.

## Versions and strictness

Most subcontract models require a `version: ModelSemVer` with no default. `ModelEffectSubcontract` and `ModelComputeSubcontract` default it to 1.0.0, and `ModelChainScenarioSubcontract` and `ModelDbOwnershipSubcontract` have no `version` field. `ModelHealthCheckSubcontract` and `ModelWorkflowCoordinationSubcontract` also have a `subcontract_version` field. In YAML, a version is a mapping (`{major: 1, minor: 0, patch: 0}`); `ModelSemVer` rejects a plain string such as `"1.0.0"`.

Strictness differs between models, and this matters when you write YAML:

- `extra="forbid"` (an unknown key is an error): `ModelEffectSubcontract`, `ModelComputeSubcontract`, `ModelEventBusSubcontract`, `ModelWorkflowCoordinationSubcontract`, `ModelChainScenarioSubcontract`.
- `extra="ignore"` (an unknown key is dropped without an error): all the others, including `ModelFSMSubcontract` and its state and transition models, `ModelCachingSubcontract`, `ModelAggregationSubcontract`, `ModelRoutingSubcontract`, `ModelEventTypeSubcontract`, `ModelHandlerRoutingSubcontract`, `ModelHealthCheckSubcontract`, `ModelRetrySubcontract` and `ModelCircuitBreakerSubcontract`.

On an `ignore` model, a misspelled field name configures nothing and raises no error. Take field names from the model file.

## How a node uses its subcontract

| Archetype | Subcontract read at run time |
|---|---|
| Reducer | `NodeReducer` inherits `MixinFSMExecution`. When it is constructed, if the node's contract has a `state_machine`, it keeps it as `fsm_contract` and initializes the FSM state; otherwise FSM capability is inactive. `execute_fsm_transition(fsm_contract, trigger, context)` runs one transition. |
| Effect | `NodeEffect.process(input_data: ModelEffectInput)` uses its `effect_subcontract: ModelEffectSubcontract` unless the contract's `handler_routing` names a default handler, which it dispatches to instead. The attribute is `None` until the constructor loads it from `contract_data` or you set it. See [Effect Subcontracts](../guides/onex-effect-subcontracts.md). |
| Compute | `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` runs a declared pipeline. |
| Compute, orchestrator | `NodeCompute` and `NodeOrchestrator` build a routing table from the contract's `handler_routing` when they are constructed (`MixinHandlerRouting`). |
| Any | In `omnibase_infra`, `EventBusSubcontractWiring` reads a node's `event_bus` subcontract to wire its topic subscriptions. |

## The FSM subcontract

`ModelFSMSubcontract` (`model_fsm_subcontract.py`) is the subcontract a developer meets most often. Its required fields are `version`, `state_machine_name`, `state_machine_version`, `description`, `states`, `initial_state` and `transitions`. Optional fields include `terminal_states`, `error_states`, `operations`, `persistence_enabled`, `recovery_enabled`, `rollback_enabled` and `transition_timeout_ms`.

- Each state is a `ModelFSMStateDefinition`. It requires `version`, `state_name`, `state_type` and `description`, and takes `is_terminal`, `is_recoverable`, `timeout_ms`, `entry_actions`, `exit_actions`, `required_data` and `optional_data`.
- Each transition is a `ModelFSMStateTransition`. It requires `version`, `transition_name`, `from_state`, `to_state` and `trigger`, and takes `priority`, `conditions`, `actions`, `is_atomic`, `retry_enabled` and `max_retries`.

This excerpt is from a real FSM in `omnibase_core` (`src/omnibase_core/contracts/node_announce/node_announce_lifecycle.yaml`), shortened:

```yaml
state_transitions:
  version: &v {major: 1, minor: 0, patch: 0}
  state_machine_name: node_announce_fsm
  state_machine_version: *v
  description: One contract of one installed node package, from the package's own metadata to the catalog's
    acknowledgement
  initial_state: package_found
  terminal_states: [withdrawn]
  error_states: [announce_refused]
  states:
    - {version: *v, state_name: package_found, state_type: operational, description: "an installed package
        names a contract path in its own metadata"}
    - {version: *v, state_name: withdrawn, state_type: terminal, is_terminal: true, is_recoverable: false,
      description: "the package is gone; the catalog is told and the name stops being startable"}
  transitions:
    - {version: *v, transition_name: read_contract, from_state: package_found, to_state: contract_read,
      trigger: contract_file_read}
    - {version: *v, transition_name: retry_announce, from_state: announced, to_state: hashed, trigger: acknowledgement_timeout,
      retry_enabled: true, max_retries: 3}
```

[Pure FSM Reducer Pattern](onex-pure-fsm-reducer-pattern.md) describes how reducers use an FSM.

## Field reference for the other subcontracts

The model file is the reference. These are the top-level fields of the subcontracts most often asked about:

| Subcontract | Top-level fields |
|---|---|
| `ModelCachingSubcontract` | `caching_enabled`, `cache_strategy`, `cache_backend`, `max_entries`, `max_memory_mb`, `key_strategy`, `invalidation_policy`, `distribution_config`, `performance_config`, `warm_up_enabled`, `warm_up_sources`, `multi_level_enabled`, `promotion_threshold`, ... |
| `ModelAggregationSubcontract` | `aggregation_enabled`, `aggregation_mode`, `aggregation_functions` (a list of function names), `function_definitions`, `grouping`, `windowing`, `statistical`, `performance`, `null_handling_strategy`, ... |
| `ModelRoutingSubcontract` | `routing_enabled`, `routing_strategy`, `default_target`, `routes` (a list of `ModelRouteDefinition`), `load_balancing` (`ModelLoadBalancing`), `circuit_breaker`, `transformation` (`ModelRequestTransformation`), ... |
| `ModelEventTypeSubcontract` | `primary_events`, `event_categories`, `publish_events`, `subscribe_events`, `event_routing`, `event_definitions`, `routing_config`, `delivery_guarantee`, ... |
| `ModelEventBusSubcontract` | `publish_topics`, `subscribe_topics`, `dlq_topics`, `publish_topic_metadata`, `subscribe_topic_metadata`, `request_response`, plus queueing, retry and metrics settings |
| `ModelHandlerRoutingSubcontract` | `version`, `routing_strategy`, `handlers`, `default_handler` |
| `ModelWorkflowCoordinationSubcontract` | `subcontract_name`, `subcontract_version`, `applicable_node_types`, `max_concurrent_workflows`, `default_workflow_timeout_ms`, `node_coordination_timeout_ms`, `checkpoint_interval_ms`, `auto_retry_enabled`, `parallel_execution_enabled`, ... |
| `ModelHealthCheckSubcontract` | `check_interval_ms` (5000 or more), `failure_threshold`, `recovery_threshold`, `timeout_ms`, `include_dependency_checks`, `include_component_checks`, `enable_health_score_calculation`, ... |
| `ModelRetrySubcontract` | `max_retries`, `base_delay_seconds`, `backoff_strategy`, `backoff_multiplier`, `max_delay_seconds`, `jitter_enabled`, `retryable_error_codes`, `non_retryable_error_codes`, ... |
| `ModelCircuitBreakerSubcontract` | `failure_threshold`, `half_open_max_calls`, `success_threshold`, `timeout_seconds`, `window_size_seconds`, `failure_rate_threshold`, ... |
| `ModelDiscoverySubcontract` | `enabled`, `auto_start`, `response_throttle_seconds`, `discovery_channels`, `advertise_capabilities`, `include_introspection`, `enable_health_checks`, `ignore_invalid_requests`, `max_error_count_before_disable`, ... |
| `ModelIntrospectionSubcontract` | `introspection_enabled`, `include_metadata`, `include_contract`, `include_input_schema`, `include_output_schema`, `depth_limit`, `exclude_fields`, ... (see [Introspection Subcontract](../guides/onex-introspection-subcontract.md)) |
| `ModelEventHandlingSubcontract` | `enabled`, `subscribed_events`, `auto_subscribe_on_init`, `event_filters`, `dead_letter_channel`, `dead_letter_max_events`, `handler_timeout_seconds`, ... |
| `ModelLifecycleSubcontract` | `startup_timeout_seconds`, `shutdown_timeout_seconds`, `enable_graceful_shutdown`, `auto_register_on_startup`, `pre_startup_hooks`, `post_startup_hooks`, ... |
| `ModelObservabilitySubcontract` | `enabled`, `log_level`, `enable_structured_logging`, `metrics_policy`, `enable_tracing`, `trace_sampling_rate`, `enable_profiling`, ... |
| `ModelToolExecutionSubcontract` | `enabled`, `timeout_seconds`, `max_parallel_executions`, `queue_overflow_policy`, `retry_on_failure`, `capture_output`, ... |

## What you can rely on, and the limits

- The subcontract classes and the contract fields listed above exist in `omnibase_core`, and the contract models reject top-level keys they do not declare.
- A subcontract with no contract field is a model you build in code. Nothing loads it from a node contract for you.
- On models with `extra="ignore"`, wrong keys are dropped without an error.
- A contract model accepts only the subcontract fields it declares, as listed above.

## Related pages

- [Mixin Architecture](onex-mixin-architecture.md)
- [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md)
- [Contract System](onex-contract-system.md)
- [Effect Subcontracts](../guides/onex-effect-subcontracts.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
