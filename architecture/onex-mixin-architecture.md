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

Mixins are not one of those building blocks. They are Python classes in the implementation layer of `omnibase_core` that the four archetype base classes (`NodeEffect`, `NodeCompute`, `NodeReducer`, `NodeOrchestrator`) are assembled from. The repository map calls these plugin-style base classes migration debt: new work does not subclass them, and the target is zero. A node created with the scaffold (`onex new node`, see [Your first node](../guides/omnibase-core-first-node.md)) is a plain class with no base class and no mixins; the runtime finds its handler through the contract's `handler_routing.default_handler`.

`omnibase_core` records a migration plan for the mixins themselves in `src/omnibase_core/mixins/mixin_capability_mapping.yaml`. Each entry names a mixin and the handler it is to become (`mixin_name`, `handler_contract_stub`, `handler_type_category`, `capability_set`, `nondeterminism_classification`, `phase`, `migration_priority`, `ordering_constraints`, `legacy_shim_required`, `conversion_evidence`). `scripts/mixin_dependency_graph.py` reads that file.

You still need this page if you read or maintain code that subclasses the archetype base classes. In `omnibase_infra`, for example, most node classes subclass one of them.

## Mixin and subcontract are different things

| | Mixin | Subcontract |
|---|---|---|
| What it is | A Python class that adds methods and state to a node class | A Pydantic model that describes configuration |
| Where it lives | `omnibase_core.mixins` (`src/omnibase_core/mixins/`) | `omnibase_core.models.contracts.subcontracts` (`src/omnibase_core/models/contracts/subcontracts/`) |
| Example | `MixinFSMExecution` | `ModelFSMSubcontract` |
| How a node gets it | Inheritance | A field on a contract model, or an argument passed to a mixin method |

The two are linked only where a mixin method takes a subcontract as an argument. For example, `MixinFSMExecution.execute_fsm_transition(fsm_contract: ModelFSMSubcontract, trigger: str, context)` and `MixinComputeExecution.execute_contract_pipeline(contract: ModelComputeSubcontract, ...)` both work that way. Most mixins read no subcontract at all. [Mixin-Subcontract Mapping](../guides/onex-mixin-subcontract-mapping.md) goes through each pairing, and [Subcontract Architecture](onex-subcontract-architecture.md) describes the subcontract package.

## What is in the mixin package

`src/omnibase_core/mixins/` defines 40 classes whose names start with `Mixin`, one per module, and exports them lazily from `omnibase_core.mixins`. A 41st mixin used by the archetypes, `MixinNodeDispatch`, lives outside that package in `omnibase_core.runtime.mixin_node_dispatch`. The mixins fall into a few groups:

| Group | Classes |
|---|---|
| Archetype execution | `MixinEffectExecution`, `MixinComputeExecution`, `MixinFSMExecution`, `MixinWorkflowExecution`, `MixinContractStateReducer`, `MixinHandlerRouting`, `MixinNodeExecutor`, `MixinEventDrivenNode` |
| Service operation | `MixinNodeService`, `MixinHealthCheck`, `MixinMetrics`, `MixinCaching`, `MixinEventBus`, `MixinEventHandler`, `MixinNodeLifecycle`, `MixinToolExecution`, `MixinTraceCapture` |
| Discovery and introspection | `MixinDiscoveryResponder`, `MixinDiscovery`, `MixinNodeIntrospection`, `MixinIntrospectionPublisher`, `MixinIntrospectFromContract`, `MixinRequestResponseIntrospection`, `MixinDebugDiscoveryLogging`, `MixinServiceRegistry` |
| Contract handling | `MixinContractMetadata`, `MixinContractPublisher`, `MixinNodeIdFromContract`, `MixinNodeSetup`, `MixinNodeTypeValidator` |
| Serialization and values | `MixinSerializable`, `MixinYAMLSerialization`, `MixinCanonicalYAMLSerializer`, `MixinHashComputation`, `MixinLazyEvaluation`, `MixinLazyValue`, `MixinSensitiveFieldRedaction`, `MixinTruncationValidation`, `MixinFailFast`, `MixinCLIHandler` |

[Mixin Classification](onex-mixin-classification.md) lists them one by one.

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
from omnibase_core.nodes.node_reducer import NodeReducer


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

The contract models also do two node-type checks of their own. Each archetype contract inherits `MixinNodeTypeValidator`, which maps architecture names such as `"compute"` to `EnumNodeType` members such as `COMPUTE_GENERIC`. The compute and effect contract models also call `ModelSubcontractConstraintValidator.validate_node_subcontract_constraints` (`omnibase_core.models.utils.model_subcontract_constraint_validator_class`), which refuses subcontracts that do not fit the archetype. A compute contract may not carry `state_management`, `aggregation` or `state_transitions`, and an effect contract may not carry `state_management` or `aggregation`. The validator's rule table also has rules for reducers (none refused) and orchestrators (`state_management` refused), but the reducer and orchestrator contract models do not call it.

At run time, a base class reads its subcontract either from the contract or from an attribute you set:

- `NodeReducer`: when it is constructed, if the node has a `contract` with a `state_machine`, the reducer keeps it as `fsm_contract` and calls `initialize_fsm_state`. Without one, FSM capability is inactive.
- `NodeEffect`: it has an `effect_subcontract: ModelEffectSubcontract | None` attribute, which is set after construction (its docstring also describes loading it through `MixinContractMetadata`). `ModelContractEffect` has no field for it. [Effect Subcontracts](../guides/onex-effect-subcontracts.md) covers the effect subcontract.

There is also an older reference form. `ModelSubcontractReference(path, integration_field)` (`omnibase_core.models.core.model_subcontract_reference`) is the item type of `ModelContractContent.subcontracts`, a field of the older contract-content model used by the contract loader and cache. No code in `omnibase_core` reads `integration_field`, the four archetype contract models reject a `subcontracts:` key, and no contract in `omnibase_infra` or `omnimarket` uses the form.

## The mixin catalog

`src/omnibase_core/mixins/mixin_metadata.yaml` is a catalog of mixins, written for discovery and code generation. Each top-level key (`mixin_retry:`, `mixin_health_check:`, ...) holds an entry validated by `ModelMixinMetadata` (`omnibase_core.models.core.model_mixin_metadata`). Its fields are `name`, `description`, `version` (a `ModelMixinVersion` with `major`, `minor`, `patch`), `category`, `requires`, `compatible_with`, `incompatible_with`, `config_schema`, `usage_examples`, `presets`, `code_patterns`, `implementation_notes`, `performance` and `documentation_url`. `MixinDiscovery` (`omnibase_core.mixins.mixin_discovery`) loads the file and answers queries such as `get_mixins_by_category`, `find_compatible_mixins` and `validate_composition`. [Mixin YAML Schema](../guides/onex-mixin-development-02-mixin-yaml-schema.md) documents the format.

The catalog and the classes do not match one to one:

- Six entries describe a mixin that has no Python class: `MixinRetry`, `MixinCircuitBreaker`, `MixinLogging`, `MixinSecurity`, `MixinSerialization` and `MixinValidation`.
- The `mixin_introspection` entry is named `MixinIntrospection`, while the class is `MixinNodeIntrospection`.
- `MixinTraceCapture` has no entry.

No YAML format defines a mixin's behaviour, and no loader for one exists. A mixin is its Python class. The catalog describes classes; it does not create them.

## What you can rely on, and the limits

- The mixin classes, the four archetype base classes and the four service wrappers exist as listed above, in `omnibase_core`.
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
