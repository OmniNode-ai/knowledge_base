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

## Where mixins sit in the architecture

The ONEX architecture has three building blocks: a **contract** (a YAML file that declares a node's identity, routing, topics and parameters), a **node** (a thin shell of one of four archetypes: EFFECT, COMPUTE, REDUCER or ORCHESTRATOR) and a **handler** (the class that holds the logic, with the shape `handle(self, request: ModelX) -> ModelY`).

Mixins are not one of those building blocks. They are Python classes in `omnibase_core` that the four archetype base classes (`NodeEffect`, `NodeCompute`, `NodeReducer`, `NodeOrchestrator`) are assembled from. The repository map says that legacy plugin-style base classes in the implementation layer are migration debt that new work does not subclass. For a new node, follow the contract, node and handler shape. A node created with the scaffold (`onex new node`, see [Your first node](../guides/omnibase-core-first-node.md)) is a plain class with no base class and no mixins, and its contract binds the handler through `handler_routing.default_handler`.

`omnibase_core` records a migration plan for the mixins themselves in `src/omnibase_core/mixins/mixin_capability_mapping.yaml`. Each entry names a mixin and the handler it is to become (`mixin_name`, `handler_contract_stub`, `handler_type_category`, `capability_set`, `nondeterminism_classification`, `phase`, `migration_priority`, `ordering_constraints`, `legacy_shim_required`, `conversion_evidence`). `scripts/mixin_dependency_graph.py` reads that file.

You need this page when you read or maintain code that subclasses the archetype base classes. In `omnibase_infra`, for example, most node classes do.

## Mixin and subcontract are different things

| | Mixin | Subcontract |
|---|---|---|
| What it is | A Python class that adds methods and state to a node class | A Pydantic model that describes configuration |
| Where it lives | `omnibase_core.mixins` (`src/omnibase_core/mixins/`) | `omnibase_core.models.contracts.subcontracts` (`src/omnibase_core/models/contracts/subcontracts/`) |
| Example | `MixinFSMExecution` | `ModelFSMSubcontract` |
| How a node gets it | Inheritance | A field on a contract model, or an argument passed to a mixin method |

The two are linked only where a mixin's code takes or reads a subcontract. For example, `MixinFSMExecution.execute_fsm_transition(fsm_contract: ModelFSMSubcontract, trigger: str, context)` and `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` both work that way. Most mixins read no subcontract at all. [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md) goes through each pairing, and [Subcontract Architecture](onex-subcontract-architecture.md) describes the subcontract package.

## What is in the mixin package

`src/omnibase_core/mixins/` holds the mixin classes, one module per mixin, and most of them are exported lazily from `omnibase_core.mixins` (`MixinDiscovery`, `MixinLazyValue`, `MixinMetrics` and `MixinNodeService` are not in that export list, so import them from their own modules). One more mixin that the archetypes use, `MixinNodeDispatch`, lives outside the package, in `omnibase_core.runtime.mixin_node_dispatch`. Their names say what they add: `MixinFSMExecution`, `MixinWorkflowExecution`, `MixinHandlerRouting`, `MixinCaching`, `MixinHealthCheck`, `MixinMetrics`, `MixinEventBus`, `MixinDiscoveryResponder` and so on.

## How mixins reach a node

A developer meets mixins through the archetype base classes in `src/omnibase_core/nodes/`. Each one is `NodeCoreBase` (from `omnibase_core.infrastructure.node_core_base`) plus a fixed set of mixins:

| Base class | Composition | Entry point |
|---|---|---|
| `NodeEffect` | `NodeCoreBase, MixinEffectExecution, MixinHandlerRouting, MixinNodeDispatch` | `async process(self, input_data: ModelEffectInput) -> ModelEffectOutput` |
| `NodeCompute[T_Input, T_Output]` | `NodeCoreBase, MixinHandlerRouting` | `async process(self, input_data: ModelComputeInput[T_Input]) -> ModelComputeOutput[T_Output]` |
| `NodeReducer[T_Input, T_Output]` | `NodeCoreBase, MixinFSMExecution` | `async process(self, input_data: ModelReducerInput[T_Input], ...)` |
| `NodeOrchestrator` | `NodeCoreBase, MixinWorkflowExecution, MixinHandlerRouting, MixinNodeDispatch` | `async process(...)` |

Every base class takes one constructor argument, `container: ModelONEXContainer`, the dependency-injection container.

On top of these, `omnibase_core.nodes` defines four ready-made service wrappers that add the service mixins:

| Wrapper | Composition (in MRO order) |
|---|---|
| `ModelServiceEffect` | `MixinNodeService, NodeEffect, MixinHealthCheck, MixinEventBus, MixinMetrics` |
| `ModelServiceCompute` | `MixinNodeService, NodeCompute, MixinHealthCheck, MixinCaching, MixinMetrics` |
| `ModelServiceReducer` | `MixinNodeService, NodeReducer, MixinHealthCheck, MixinCaching, MixinMetrics` |
| `ModelServiceOrchestrator` | `MixinNodeService, NodeOrchestrator, MixinHealthCheck, MixinEventBus, MixinMetrics` |

A node built on these classes looks like this real reducer from `omnibase_infra` (`src/omnibase_infra/nodes/node_chain_verify_reducer/node.py`). The class adds nothing; the FSM comes from the `state_machine` block of its `contract.yaml` and the logic lives in the node's `handlers/` package:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

from omnibase_core.nodes.node_reducer import NodeReducer

if TYPE_CHECKING:
    from omnibase_core.models.container import ModelONEXContainer


class NodeChainVerifyReducer(NodeReducer):
    """Declarative reducer for chain verification FSM.

    All behavior is defined in contract.yaml -- no custom logic here.
    """

    def __init__(self, container: ModelONEXContainer) -> None:
        """Initialize with container dependency injection."""
        super().__init__(container)
```

No code checks which mixins a node class may combine. The node-type checks that do exist are on the contract side, described next.

## How mixins and contracts meet

Contract models are Pydantic classes in `omnibase_core.models.contracts`: `ModelContractBase` and the four archetype models `ModelContractCompute`, `ModelContractEffect`, `ModelContractReducer` and `ModelContractOrchestrator`. All of them set `extra="forbid"`, so a contract key the model does not declare fails validation. Subcontracts enter a contract only through fields the model declares by name. For example, `ModelContractReducer` declares `state_machine` (a `ModelFSMSubcontract`) and `caching` (a `ModelCachingSubcontract`). The full field list per archetype is in [Subcontract Architecture](onex-subcontract-architecture.md).

Each archetype contract model inherits `MixinNodeTypeValidator`, which maps architecture names such as `"compute"` to `EnumNodeType` members such as `COMPUTE_GENERIC`. The compute and effect contract models also call `ModelSubcontractConstraintValidator.validate_node_subcontract_constraints` (`omnibase_core.models.utils.model_subcontract_constraint_validator_class`), whose rule table forbids `state_management`, `aggregation` and `state_transitions` on a compute contract and `state_management` and `aggregation` on an effect contract. Those keys are also refused by `extra="forbid"`, because neither model declares such a field.

At run time, a base class reads its subcontract either from the contract or from an attribute you set:

- `NodeReducer`: when it is constructed, if the node has a `contract` with a `state_machine`, the reducer keeps it as `fsm_contract` and calls `initialize_fsm_state`. Without one, FSM capability is inactive.
- `NodeEffect`: it has an `effect_subcontract: ModelEffectSubcontract | None` attribute. The constructor sets it from `contract_data.effect_subcontract` when the node already has `contract_data` with that key; otherwise it stays `None` until you set it. `process` first dispatches to the contract's default handler when `handler_routing` names one, and otherwise raises `ModelOnexError` if the attribute is still `None`. `ModelContractEffect` has no field for it. [Effect Subcontracts](../guides/onex-effect-subcontracts.md) covers the effect subcontract.

There is also an older reference form. `ModelSubcontractReference(path, integration_field)` (`omnibase_core.models.core.model_subcontract_reference`) is the item type of `ModelContractContent.subcontracts`, a field of the older contract-content model used by the contract loader and cache. No code in `omnibase_core` reads `integration_field`, the four archetype contract models reject a `subcontracts:` key, and no contract in `omnibase_infra` or `omnimarket` uses the form.

## The mixin catalog

`src/omnibase_core/mixins/mixin_metadata.yaml` is a catalog of mixins, described in its header as machine-readable metadata for mixin discovery and code generation. Each top-level key (`mixin_retry:`, `mixin_health_check:`, ...) holds one entry. `ModelMixinMetadataCollection.from_yaml` (`omnibase_core.models.core.model_mixin_metadata_collection`) validates each entry as a `ModelMixinMetadata`, and `MixinDiscovery` (`omnibase_core.mixins.mixin_discovery`) loads the file and answers queries such as `get_mixins_by_category`, `find_compatible_mixins` and `validate_composition`. [Mixin YAML Schema](../guides/onex-mixin-development-02-mixin-yaml-schema.md) documents the fields.

The catalog and the classes do not match one to one:

- Six entries describe a mixin that has no Python class: `MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` and `MixinValidation`.
- The `mixin_introspection` entry is named `MixinIntrospection`, while the class is `MixinNodeIntrospection`.
- `MixinTraceCapture` has no entry.

No YAML format defines a mixin's behaviour, and no loader for one exists. A mixin is its Python class. The catalog describes classes; it does not create them.

## What you can rely on, and the limits

- The archetype base classes and the four service wrappers have the compositions listed above, in `omnibase_core`.
- Contract models reject unknown keys, so a subcontract can be attached only through a field the contract model declares.
- Most subcontract models set `extra="ignore"`, so a misspelled key inside a subcontract block is dropped without an error. Check field names against the model file.
- Nothing validates which mixins a node class combines. Combining them is ordinary Python multiple inheritance, and the method resolution order decides conflicts. `ModelServiceEffect` and `ModelServiceOrchestrator` carry a `# type: ignore[misc]` because method signatures conflict between their mixins.
- For new nodes, follow the contract, node and handler shape from [Repository map and runtime concepts](repository-map-and-runtime-concepts.md) rather than adding mixins.

## Related pages

- [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md)
- [Subcontract Architecture](onex-subcontract-architecture.md)
- [Mixin Classification](onex-mixin-classification.md)
- [Mixin Development Overview](../guides/onex-mixin-development-overview.md)
- [Mixin Integration](../guides/onex-mixin-development-04-mixin-integration.md)
- [Four-Node Architecture](onex-four-node-architecture.md)
