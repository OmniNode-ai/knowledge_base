---
type: guide
status: current
date: "2026-09-02"
title: "Mixin YAML Schema Reference"
topics:
  - omnibase-core
  - mixin
  - development
  - yaml
  - schema
refs: []
---

# Mixin YAML Schema Reference

This page describes the YAML files that sit beside the mixins in `omnibase_core`, what reads them, and what they do not do. No YAML file defines a mixin's behaviour and no loader reads one: a mixin is a Python class in `omnibase_core.mixins`, explained in [Mixin Architecture](../architecture/onex-mixin-architecture.md). Configuration that a node carries in its contract is a subcontract model, described in [Subcontract Architecture](../architecture/onex-subcontract-architecture.md).

Two YAML files live in `src/omnibase_core/mixins/`:

| File | What it is | What reads it |
|---|---|---|
| `mixin_metadata.yaml` | A catalog that describes each mixin: purpose, compatibility, configuration options, presets and code patterns | `ModelMixinMetadataCollection.from_yaml(path)` and `MixinDiscovery` |
| `mixin_capability_mapping.yaml` | The plan that maps each mixin to the handler it is to be converted into | `scripts/mixin_dependency_graph.py` |

## `mixin_metadata.yaml`: the mixin catalog

### Shape

The file is one mapping. Each top-level key is a snake_case mixin key (`mixin_retry`, `mixin_health_check`, `mixin_metrics`, ...), and each value is one catalog entry. This is the real entry for `MixinMetrics`, copied from the file:

```yaml
mixin_metrics:
  name: "MixinMetrics"
  description: "Performance metrics collection, aggregation, and export with Prometheus/OpenTelemetry
    support"
  version: {major: 1, minor: 0, patch: 0}
  category: "observability"

  requires:
    - "omnibase_core.core.onex_container"
    - "omnibase_core.logging.structured"
    - "pydantic"

  compatible_with:
    - "MixinLogging"
    - "MixinHealthCheck"
    - "MixinCaching"

  incompatible_with: []

  config_schema:
    metrics_backend:
      type: "string"
      enum: ["prometheus", "opentelemetry", "statsd"]
      default: "prometheus"
    enable_histograms:
      type: "boolean"
      default: true

  usage_examples:
    - "All ONEX nodes for performance monitoring"
    - "API endpoints tracking request latency"

  version_history:
    - version: {major: 1, minor: 0, patch: 0}
      date: "2025-10-14"
      changes:
        - "Initial metadata definition"
```

### Fields

Each entry is validated by `ModelMixinMetadata` (`omnibase_core.models.core.model_mixin_metadata`). That model sets `extra="ignore"`, so keys it does not declare are dropped.

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | `str` | yes | The mixin class name, for example `"MixinMetrics"` |
| `description` | `str` | yes | |
| `version` | `ModelMixinVersion` | yes | A mapping `{major, minor, patch}`. Each value is an integer of 0 or more, and extra keys are rejected. |
| `category` | `str` | yes | The validator knows eight categories (`flow_control`, `observability`, `security`, `data_processing`, `integration`, `utility`, `state_management`, `communication`) but accepts any string. The file uses others too, such as `resilience` and `discovery`. |
| `requires` | `list[str]` | no | Module paths the mixin needs |
| `compatible_with` | `list[str]` | no | Mixin class names |
| `incompatible_with` | `list[str]` | no | Mixin class names |
| `config_schema` | `dict[str, ModelMixinConfigField]` | no | Each option has `type`, `default`, `description`, `minimum`, `maximum`, `enum` and `items` |
| `usage_examples` | `list[str]` | no | |
| `presets` | `dict[str, ModelMixinPreset]` | no | Each preset has `description` and `config` |
| `code_patterns` | `ModelMixinCodePatterns` | no | `inheritance`, `initialization`, `methods`, `properties` |
| `implementation_notes` | `list[str]` | no | |
| `performance` | `ModelMixinPerformance` | no | `overhead_per_call`, `memory_per_instance`, `recommended_max_retries`, `typical_use_cases` |
| `documentation_url` | `str` | no | |

Some entries carry keys the model does not declare: `version_history`, and on five entries `subcontract_model` and `subcontract_description`. The `subcontract_model` value names the subcontract class that configures the mixin, for example `omnibase_core.models.contracts.subcontracts.model_discovery_subcontract.ModelDiscoverySubcontract` on `mixin_discovery_responder`. Because of `extra="ignore"`, these keys are not part of the loaded `ModelMixinMetadata`.

The sub-models `ModelMixinConfigField`, `ModelMixinPreset`, `ModelMixinCodePatterns` and `ModelMixinPerformance` set `extra="forbid"`, so an unknown key inside those blocks is an error.

### Validation

`ModelMixinMetadata.validate_compatibility` raises `ModelOnexError` with `EnumCoreErrorCode.VALIDATION_FAILED` when a mixin name appears in both `compatible_with` and `incompatible_with`. Nothing else is checked. Module paths in `requires`, class names in `compatible_with`, and code in `code_patterns` are not compared with the code. Some do not exist: `omnibase_core.core.onex_container`, listed under `requires` above, is not a module in the package.

### Reading the catalog

From a checkout of `omnibase_core`:

```python
from omnibase_core.models.core.model_mixin_metadata_collection import (
    ModelMixinMetadataCollection,
)

catalog = ModelMixinMetadataCollection.from_yaml(
    "src/omnibase_core/mixins/mixin_metadata.yaml"
)
metrics = catalog.get_mixin("mixin_metrics")
```

`get_mixin` accepts either the entry key or the class name. `ModelMixinMetadataCollection` also offers `get_mixins_by_category`, `validate_compatibility(mixin_names)`, `get_all_categories` and `get_mixin_count`. `MixinDiscovery(mixins_path=None)` (`omnibase_core.mixins.mixin_discovery`) reads the same file from the package's own `mixins/` directory, or from a directory you pass, and offers `get_all_mixins`, `get_mixins_by_category`, `find_compatible_mixins`, `get_mixin_dependencies`, `get_mixin` and `validate_composition`.

### What the catalog covers

The file has 45 entries, and they do not match the classes one to one:

- `MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` and `MixinValidation` have entries but no Python class.
- The `mixin_introspection` entry names `MixinIntrospection`; the class is `MixinNodeIntrospection`.
- `MixinTraceCapture` is a class with no entry.

## `mixin_capability_mapping.yaml`: the mixins-to-handlers plan

This file lists each mixin under a top-level `mixins:` list, with the handler it is planned to become. A real entry:

```yaml
mixins:
  - mixin_name: MixinHashComputation
    handler_contract_stub: contracts/handlers/hash_computation_handler.yaml
    handler_type_category: compute
    capability_set: [hash_computation, integrity_verification]
    nondeterminism_classification: deterministic
    phase: 1
    migration_priority: 1
    ordering_constraints: []
    legacy_shim_required: true
    conversion_evidence: null
```

The file's own header defines the values. `handler_type_category` is `compute`, `effect` or `nondeterministic_compute`. `nondeterminism_classification` is `deterministic`, `time`, `random`, `network` or `external_state`. `phase` runs from 1 (pure compute) to 4 (orchestration), and `migration_priority` from 1 (highest) to 5. `scripts/mixin_dependency_graph.py` builds a dependency graph from the file. `ModelMixinMapping` (`omnibase_core.models.core.model_mixin_mapping`) models a subset of these fields: it has no `phase`, `migration_priority` or `ordering_constraints` and it forbids extra keys, so the script does not load the file through it.

## Node type names

Two spellings are in use. `EnumNodeKind` (`omnibase_core.enums.enum_node_kind`) has lowercase values: `effect`, `compute`, `reducer`, `orchestrator` and `runtime_host`. The `applicable_node_types` field on `ModelHealthCheckSubcontract` and `ModelWorkflowCoordinationSubcontract` is a plain `list[str]` whose default uses uppercase strings such as `"COMPUTE"`.

## Where to go next

- [Creating Mixins](onex-mixin-development-01-creating-mixins.md)
- [Pydantic Models for Mixins](onex-mixin-development-03-pydantic-models.md)
- [Mixin Integration](onex-mixin-development-04-mixin-integration.md)
- [Best Practices](onex-mixin-development-05-best-practices.md)
- [Mixin-Subcontract Mapping](onex-mixin-subcontract-mapping.md)
