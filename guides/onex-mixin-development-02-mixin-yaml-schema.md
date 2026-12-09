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

## The two files

Two YAML files live in `src/omnibase_core/mixins/`:

- `mixin_metadata.yaml` is a catalog that describes mixins: purpose, compatibility, configuration options, presets and code patterns. Each top-level key is a snake_case mixin key such as `mixin_metrics`. `ModelMixinMetadataCollection.from_yaml(path)` and `MixinDiscovery` read it.
- `mixin_capability_mapping.yaml` is the plan that maps each mixin to the handler it is to be converted into. `scripts/mixin_dependency_graph.py` builds a dependency graph from it.

## Reading the catalog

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

`get_mixin` accepts either the entry key or the class name. `ModelMixinMetadataCollection` also offers `get_mixins_by_category`, `validate_compatibility(mixin_names)`, `get_all_categories` and `get_mixin_count`.

`MixinDiscovery(mixins_path=None)` (`omnibase_core.mixins.mixin_discovery`) reads the same file from the package's own `mixins/` directory, or from a directory you pass, and offers `get_all_mixins`, `get_mixins_by_category`, `find_compatible_mixins`, `get_mixin_dependencies`, `get_mixin` and `validate_composition`.

`ModelMixinMetadata.validate_compatibility` (`omnibase_core.models.core.model_mixin_metadata`) raises `ModelOnexError` with `EnumCoreErrorCode.VALIDATION_FAILED` when a mixin name appears in both `compatible_with` and `incompatible_with`.

## Current limits

- In `omnibase_core`, the catalog entries do not match the mixin classes one to one: `MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` and `MixinValidation` have entries but no Python class, the `mixin_introspection` entry names `MixinIntrospection` while the class is `MixinNodeIntrospection`, and `MixinTraceCapture` is a class with no entry.
- In `omnibase_core`, some module paths listed under an entry's `requires` do not exist; the `mixin_metrics` entry, for example, requires `omnibase_core.core.onex_container`, which is not a module in the package.

## Where to go next

- [Creating Mixins](onex-mixin-development-01-creating-mixins.md)
- [Pydantic Models for Mixins](onex-mixin-development-03-pydantic-models.md)
- [Mixin Integration](onex-mixin-development-04-mixin-integration.md)
- [Best Practices](onex-mixin-development-05-best-practices.md)
- [Mixin-Subcontract Mapping](onex-mixin-subcontract-mapping.md)
