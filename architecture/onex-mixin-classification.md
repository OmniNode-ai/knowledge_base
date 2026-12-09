---
type: architecture
status: accepted
date: "2026-09-02"
title: "Mixin Classification Reference"
topics:
  - omnibase-core
  - mixin
  - classification
refs: []
---

<!-- Migrated from omnibase_core:docs/architecture/MIXIN_CLASSIFICATION.md on 2026-09-02 -->

# Mixin Classification Reference

> **Version**: 1.1.0

> **Note**: The Target Location column is a proposed migration that has not been done; every mixin below still lives in `src/omnibase_core/mixins/`. Under the canon in [Repository Map and Runtime Concepts](./repository-map-and-runtime-concepts.md) ("Current Versus Target State"), legacy plugin-style base classes and mixins are migration debt with a target of zero. The R/H/D classification below describes each mixin's responsibility.

---

## R/H/D Classification System

**Quick Reference**: R = Runtime, H = Handler, D = Domain

All mixins in omnibase_core are classified into three categories based on their responsibilities.

> **Note**: The tables below include both behavioral mixins and supporting data models. Data models (prefixed with `Model` rather than `Mixin`) are Pydantic classes used by mixins but are not behavioral mixins themselves. They are included for completeness as they reside in `models/mixins/`.

### Runtime (R) - Infrastructure Concerns

Cross-cutting concerns applied consistently across all node types.

**Characteristics**:
- Node lifecycle, identity, and infrastructure management
- Observability (metrics, logging, health)
- Event bus integration
- Applied to every node automatically

**Migration Target**: `NodeRuntime` / `NodeInstance` services

### Handler (H) - I/O Operations

External service integrations that perform I/O operations.

**Characteristics**:
- Network, database, file system, or external process operations
- Deployment-specific configurations
- Multiple implementations (mock vs. production)
- Implements SPI protocols

**Migration Target**: `omnibase_infra/handlers/` (NOT core - violates Core I/O Invariant)

### Domain (D) - Pure Business Logic

Pure computation with no side effects or runtime dependencies.

**Characteristics**:
- No I/O, no event bus, no external calls
- Stateless or explicitly state-passing
- Easily unit testable in isolation
- Framework-agnostic

**Migration Target**: `omnibase_core/utils/` and `omnibase_core/domain/`

---

## Classification Summary

| Classification | Mixins | Data Models | Total |
|----------------|--------|-------------|-------|
| **Runtime (R)** | 22 | 1 | 23 |
| **Handler (H)** | 3 | 1 | 4 |
| **Domain (D)** | 15 | 2 | 17 |
| **Total** | **40** | **4** | **44** |

> **Data Models in `models/mixins/`**: `ModelCompletionData` (R), `ModelLogData` (D), `ModelNodeIntrospectionData` (D), `ModelServiceRegistryEntry` (H)

---

## Complete Mixin Classification Table

| # | Mixin Name | Purpose | Class | Target Location |
|---|------------|---------|-------|-----------------|
| 1 | `MixinCaching` | In-memory caching for node operations | R | `NodeRuntime.cache_service` |
| 2 | `ModelCompletionData` | Tracks completion status/progress *(Data Model)* | R | `models/mixins/model_completion_data.py` |
| 3 | `MixinLazyValue` | Lazy evaluation wrapper class | D | `utils/lazy.py` |
| 4 | `MixinMetrics` | Prometheus-style metrics collection | R | `NodeRuntime.metrics_service` |
| 5 | `MixinNodeSetup` | Standard node initialization | R | `NodeRuntime.__init__()` |
| 6 | `MixinDiscovery` | Service discovery client | H | `omnibase_infra/handlers/discovery_handler.py` |
| 7 | `MixinFSMExecution` | Finite state machine execution | D | `domain/fsm/executor.py` |
| 8 | `MixinSerializable` | Basic serialization interface | D | `utils/serialization.py` |
| 9 | `MixinCanonicalYAMLSerializer` | Canonical YAML serialization | D | `utils/canonical_yaml.py` |
| 10 | `MixinCLIHandler` | CLI argument parsing/handling | H | `omnibase_infra/handlers/cli_handler.py` |
| 11 | `MixinContractMetadata` | Contract metadata extraction | D | `utils/contract_metadata.py` |
| 12 | `MixinContractStateReducer` | Contract-driven state reduction | D | `domain/fsm/contract_reducer.py` |
| 13 | `MixinDebugDiscoveryLogging` | Debug logging for discovery | R | `NodeRuntime.logger` (debug mode) |
| 14 | `MixinDiscoveryResponder` | Responds to discovery requests | R | `NodeRuntime.discovery_responder` |
| 15 | `MixinEventBus` | Event bus connection management | R | `NodeRuntime.event_bus` |
| 16 | `MixinEventDrivenNode` | Base event-driven node behavior | R | `NodeRuntime` (core) |
| 17 | `MixinEventHandler` | Event handler registration | R | `NodeRuntime.event_handlers` |
| 18 | `MixinComputeExecution` | Compute node execution logic | R | `NodeRuntime.compute_executor` |
| 19 | `MixinFailFast` | Fail-fast validation patterns | D | `utils/fail_fast.py` |
| 20 | `MixinHashComputation` | SHA256 hash for metadata blocks | D | `utils/hash.py` |
| 21 | `MixinHealthCheck` | Health check implementation | R | `NodeRuntime.health_service` |
| 22 | `MixinEffectExecution` | Effect node execution logic | R | `NodeRuntime.effect_executor` |
| 23 | `MixinIntrospectFromContract` | Load introspection from contract | D | `utils/contract_introspection.py` |
| 24 | `MixinNodeIntrospection` | Node introspection response | R | `NodeRuntime.introspection_service` |
| 25 | `MixinIntrospectionPublisher` | Publish introspection events | R | `NodeRuntime.introspection_publisher` |
| 26 | `MixinLazyEvaluation` | Lazy evaluation patterns | D | `utils/lazy.py` |
| 27 | `ModelLogData` | Structured log data model *(Data Model)* | D | `models/mixins/model_log_data.py` |
| 28 | `MixinNodeExecutor` | Persistent executor mode | R | `NodeRuntime.executor_service` |
| 29 | `MixinNodeIdFromContract` | Load node ID from contract | D | `utils/node_id.py` |
| 30 | `ModelNodeIntrospectionData` | Introspection data container *(Data Model)* | D | `models/mixins/model_node_introspection_data.py` |
| 31 | `MixinNodeLifecycle` | Node lifecycle events | R | `NodeRuntime.lifecycle_manager` |
| 32 | `MixinNodeService` | Service interface for nodes | R | `NodeRuntime.service_interface` |
| 33 | `MixinSensitiveFieldRedaction` | Sensitive field redaction | D | `utils/redaction.py` |
| 34 | `MixinRequestResponseIntrospection` | Real-time introspection | R | `NodeRuntime.realtime_introspection` |
| 35 | `MixinServiceRegistry` | Service registry maintenance | H | `omnibase_infra/handlers/service_registry_handler.py` |
| 36 | `MixinToolExecution` | Tool execution event handling | R | `NodeRuntime.tool_executor` |
| 37 | `MixinContractPublisher` | Contract event publishing | R | `NodeRuntime.contract_publisher` |
| 38 | `MixinWorkflowExecution` | Workflow execution from contracts | R | `NodeRuntime.workflow_executor` |
| 39 | `MixinYAMLSerialization` | YAML serialization with comments | D | `utils/yaml_serialization.py` |
| 40 | `MixinNodeTypeValidator` | Validates node type constraints | D | `utils/node_type_validation.py` |
| 41 | `MixinTruncationValidation` | Truncation boundary validation | D | `utils/truncation.py` |
| 42 | `MixinHandlerRouting` | Contract-driven handler routing | R | not assigned |
| 43 | `MixinTraceCapture` | Automatic execution trace capture | R | not assigned |
| 44 | `ModelServiceRegistryEntry` | Registry entry for a discovered service/tool *(Data Model)* | H | `models/mixins/model_service_registry_entry.py` |

---

## Mixins by Classification

### Runtime (R) - 22 Mixins + 1 Data Model

| Mixin | Target |
|-------|--------|
| `MixinCaching` | `NodeRuntime.cache_service` |
| `ModelCompletionData` *(Data Model)* | `models/mixins/model_completion_data.py` |
| `MixinComputeExecution` | `NodeRuntime.compute_executor` |
| `MixinContractPublisher` | `NodeRuntime.contract_publisher` |
| `MixinMetrics` | `NodeRuntime.metrics_service` |
| `MixinNodeSetup` | `NodeRuntime.__init__()` |
| `MixinDebugDiscoveryLogging` | `NodeRuntime.logger` |
| `MixinDiscoveryResponder` | `NodeRuntime.discovery_responder` |
| `MixinEffectExecution` | `NodeRuntime.effect_executor` |
| `MixinEventBus` | `NodeRuntime.event_bus` |
| `MixinEventDrivenNode` | `NodeRuntime` (core) |
| `MixinEventHandler` | `NodeRuntime.event_handlers` |
| `MixinHealthCheck` | `NodeRuntime.health_service` |
| `MixinNodeIntrospection` | `NodeRuntime.introspection_service` |
| `MixinIntrospectionPublisher` | `NodeRuntime.introspection_publisher` |
| `MixinNodeExecutor` | `NodeRuntime.executor_service` |
| `MixinNodeLifecycle` | `NodeRuntime.lifecycle_manager` |
| `MixinNodeService` | `NodeRuntime.service_interface` |
| `MixinRequestResponseIntrospection` | `NodeRuntime.realtime_introspection` |
| `MixinToolExecution` | `NodeRuntime.tool_executor` |
| `MixinWorkflowExecution` | `NodeRuntime.workflow_executor` |
| `MixinHandlerRouting` | not assigned |
| `MixinTraceCapture` | not assigned |

### Handler (H) - 3 Mixins + 1 Data Model

| Mixin | Target |
|-------|--------|
| `MixinDiscovery` | `omnibase_infra/handlers/discovery_handler.py` |
| `MixinCLIHandler` | `omnibase_infra/handlers/cli_handler.py` |
| `MixinServiceRegistry` | `omnibase_infra/handlers/service_registry_handler.py` |
| `ModelServiceRegistryEntry` *(Data Model)* | `models/mixins/model_service_registry_entry.py` |

### Domain (D) - 15 Mixins + 2 Data Models

| Mixin | Target |
|-------|--------|
| `MixinLazyValue` | `utils/lazy.py` |
| `MixinLazyEvaluation` | `utils/lazy.py` |
| `MixinSerializable` | `utils/serialization.py` |
| `MixinCanonicalYAMLSerializer` | `utils/canonical_yaml.py` |
| `MixinYAMLSerialization` | `utils/yaml_serialization.py` |
| `MixinContractMetadata` | `utils/contract_metadata.py` |
| `MixinContractStateReducer` | `domain/fsm/contract_reducer.py` |
| `MixinIntrospectFromContract` | `utils/contract_introspection.py` |
| `MixinFailFast` | `utils/fail_fast.py` |
| `MixinHashComputation` | `utils/hash.py` |
| `MixinSensitiveFieldRedaction` | `utils/redaction.py` |
| `MixinNodeIdFromContract` | `utils/node_id.py` |
| `MixinNodeTypeValidator` | `utils/node_type_validation.py` |
| `MixinTruncationValidation` | `utils/truncation.py` |
| `MixinFSMExecution` | `domain/fsm/executor.py` |
| `ModelLogData` *(Data Model)* | `models/mixins/model_log_data.py` |
| `ModelNodeIntrospectionData` *(Data Model)* | `models/mixins/model_node_introspection_data.py` |

---

## File Locations

All mixins are located in:

```text
src/omnibase_core/mixins/
```

Each mixin follows the naming convention: `mixin_<name>.py`. Class and file names differ for three: `mixin_introspection.py` holds `MixinNodeIntrospection`, `mixin_redaction.py` holds `MixinSensitiveFieldRedaction`, and `mixin_canonical_serialization.py` holds `MixinCanonicalYAMLSerializer`.
