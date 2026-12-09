---
type: guide
status: current
date: "2026-09-02"
title: "Protocol Discovery Guide"
topics:
  - omnibase-core
  - protocol
  - discovery
refs: []
---

<!-- Migrated from omnibase_core:docs/guides/PROTOCOL_DISCOVERY_GUIDE.md on 2026-09-02 -->

# Protocol Discovery Guide

ONEX components depend on interfaces, not on concrete classes. Those interfaces are Python `typing.Protocol` classes (structural types: any object with the right attributes and methods satisfies them, with no inheritance needed). This guide explains which package a protocol lives in, how to find the one you need, and the signatures of the protocols most developers meet first: the service registry, the event bus, and the small type protocols.

## Which package owns which protocols

Two packages define protocols, and they sit at different layers of the build-time dependency order described in [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md):

```
omnibase_core  ->  omnibase_spi  ->  omnibase_infra
 (vocabulary)     (protocols)     (implementations)
```

| Package | Location | What it holds |
|---|---|---|
| `omnibase_spi` | `src/omnibase_spi/protocols/` | The protocol catalogue: the interfaces that implementations in `omnibase_infra` and the product repositories satisfy. It also holds the `Literal...` type aliases used in those signatures. `omnibase_spi` depends on `omnibase_core`. |
| `omnibase_core` | `src/omnibase_core/protocols/` | A core-native set of protocols that core's own code needs. Core may not import `omnibase_spi` (that would make the import order circular), so the protocols core consumes are defined in core. |

The core package states this in the docstring of `omnibase_core/protocols/__init__.py`: "Core-native protocol definitions to replace SPI protocol dependencies ... without external dependencies on omnibase_spi", with the rules "Keep interfaces minimal - only define what Core actually needs" and "Use canonical Enum types for enumerated values (from omnibase_core.enums)".

The rule from the architecture page is that a new protocol interface belongs in `omnibase_spi`, unless it references core-resident runtime types. The registered exception is the local-runtime protocol family and the message-handler protocol, which live in `omnibase_core/protocols/runtime/` because core's local runtime consumes them.

Some protocol names exist in both packages (`ProtocolServiceRegistry`, `ProtocolCanonicalSerializer`, `ProtocolConfigurable` and others). They are separate definitions and are not guaranteed to match. The core `ProtocolServiceRegistry`, for example, takes enums where the spi one is typed with `Literal` aliases (see [Literal types and enums](#literal-types-and-enums)). Import the one your layer is allowed to see, and read its signature in that package.

To see the size of each set yourself, run from a clone of each repository:

```bash
git grep -h -oE '^class Protocol\w+' -- src/omnibase_core/protocols | sort -u | wc -l
git grep -h -oE '^class Protocol\w+' -- src/omnibase_spi/protocols | sort -u | wc -l
```

On the default branches the first gives 166 distinct names (in 158 `protocol_*.py` modules across 25 subpackages) and the second about 680. The numbers move as the packages change; the ratio is the useful part: the spi catalogue is several times larger than the core set.

## Finding a protocol

### Search by class name

Protocol classes are named `Protocol<Something>` and defined at module level. In core they sit in `protocol_<something>.py` modules; spi mostly follows the same naming, with some exceptions (for example `nodes/base.py` and `contracts/effect_compiler.py`). A plain search finds them all:

```bash
git grep -n '^class Protocol' -- src/omnibase_core/protocols
git grep -n '^class Protocol' -- src/omnibase_spi/protocols
```

In both packages, every module-level `class Protocol...` under `protocols/` is directly preceded by `@runtime_checkable`, so each one can be used with `isinstance()` (check this with `git grep -h -B1 -E '^class Protocol\w+'` and count the decorator lines). A runtime check only confirms that the named attributes and methods are present; it does not check their signatures. Static type checking with mypy is what checks the signatures.

### Use the package exports

`omnibase_core.protocols` re-exports most core protocols from one place, loading each name lazily on first access:

```python
from omnibase_core.protocols import (
    ProtocolEventBus,
    ProtocolServiceRegistry,
    ProtocolConfigurable,
    ProtocolValidationResult,
)
```

`sorted(omnibase_core.protocols.__all__)` lists what the top level exports. Not everything is re-exported there: the event-bus split protocols (`ProtocolEventBusPublisher`, `ProtocolEventBusSubscriber`, `ProtocolEventBusLifecycle`, `ProtocolNodeIdentity`), the `logging/` and `ticket/` protocols, and most of `runtime/` are imported from their subpackage, for example `from omnibase_core.protocols.event_bus import ProtocolEventBusPublisher`.

In `omnibase_spi`, the package-level barrel `omnibase_spi/protocols/__init__.py` is marked deprecated and frozen ("No new symbols should be added. Import directly from submodules instead"). Import from the subpackage or module, for example `from omnibase_spi.protocols.types import LiteralLogLevel`.

### Core subpackages

`src/omnibase_core/protocols/` has these subpackages:

| Subpackage | What its protocols cover |
|---|---|
| `base/` | Type variables (`T`, `T_co`, `TInterface`, `TImplementation`), `ContextValue`, `ProtocolSemVer`, `ProtocolDateTime`, model-shaped protocols such as `ProtocolHasModelDump` |
| `cache/` | `ProtocolCacheBackend`, an async backend for distributed (L2) caching |
| `capabilities/` | `ProtocolCapabilityProvider`, for capability-based discovery and registration |
| `compute/` | Infrastructure injected into compute nodes: cache, timing, parallel executor, circuit breakers, performance monitor |
| `container/` | Dependency injection: `ProtocolServiceRegistry` and its registration, factory, graph and status protocols |
| `crypto/` | `ProtocolKeyProvider` and `ProtocolMultiKeyProvider`, public-key lookup for envelope signature verification |
| `event_bus/` | Event messaging: the full bus, its publisher/subscriber/lifecycle parts, messages, envelopes, headers, node identity, Kafka adapter |
| `handler/` | Handler execution context and handler contract protocols (`contracts/` subpackage) |
| `handlers/` | `ProtocolHandlerTypeResolver` |
| `http/` | `ProtocolHttpClient` and `ProtocolHttpResponse`, so HTTP libraries can be swapped |
| `infrastructure/` | `ProtocolDatabaseConnection` and `ProtocolServiceDiscovery` |
| `intents/` | `ProtocolRegistrationRecord`, used with PostgreSQL upsert intents |
| `logging/` | `ProtocolMinimalLogger`, `ProtocolRegistryNode`, `ProtocolSmartLogFormatter` |
| `merge/` | `ProtocolMergeEngine`, merging contract patches onto base profiles |
| `metrics/` | `ProtocolMetricsBackend`, a pluggable metrics backend |
| `notifications/` | State-transition notification publisher and consumer |
| `replay/` | Deterministic replay: effect recorder, time, RNG and UUID services, audit trail, replay safety enforcer |
| `resolution/` | Capability-based dependency resolution: dependency, execution, capability and tiered resolvers |
| `runtime/` | Runtime handler and local-runtime protocols: `ProtocolMessageHandler`, `ProtocolHandlerRegistry`, local runtime bus and message, transport producer and consumer |
| `schema/` | `ProtocolSchemaLoader` and `ProtocolSchemaModel` |
| `services/` | `ProtocolSecretService`, announce bus and inventory protocols, `ProtocolDependencyFactory` |
| `storage/` | `ProtocolDiffStore`, `ProtocolStateStore`, `ProtocolTraceStore` |
| `ticket/` | Ticket-work automation dependencies: `ProtocolLinearClient`, `ProtocolFileSystem`, `ProtocolNotification` |
| `types/` | Small type protocols: configurable, executable, identifiable, nameable, serializable, validatable, and node-shaped protocols |
| `validation/` | Validators, validation results and errors, compliance rules, reports and violations |

The root of `protocols/` also has single-module protocols, among them `protocol_core.py`, `protocol_logger_like.py` (`ProtocolLoggerLike`), `protocol_payload_data.py`, `protocol_generation_config.py`, `protocol_import_tracker.py` and `protocol_replay_progress_callback.py`.

### Main spi subpackages

`src/omnibase_spi/protocols/` has about forty subpackages. The ones most developers reach first:

| Subpackage | What its protocols cover |
|---|---|
| `types/` | Shared protocol types and the `Literal...` aliases; `protocol_base_types.py` is the canonical source for base literals |
| `core/` | System-level contracts: serialization, error handling, health monitoring |
| `container/` | Dependency injection, service registry and artifact container protocols |
| `event_bus/` | Event-bus clients, producers, consumers, providers, dead-letter handling, envelopes |
| `handlers/` | `ProtocolHandler` and handler sources |
| `nodes/`, `node/` | Node protocols (`ProtocolNode`, `ProtocolComputeNode` and the other archetypes) and node configuration |
| `effects/` | Effect execution interfaces |
| `contracts/` | Contract compilers such as `ProtocolEffectContractCompiler` |
| `registry/` | Handler and capability registries |
| `validation/` | Validation utility protocols |
| `workflow_orchestration/` | Event-driven workflow orchestration |
| `mcp/`, `llm/`, `memory/` | Model Context Protocol tools, LLM providers, memory management |

For choosing among spi protocols, see the [SPI protocol selection guide](omnibase-spi-protocol-selection-guide.md) and the [SPI developer guide](omnibase-spi-developer-guide.md).

## Literal types and enums

The `Literal...` aliases (`typing.Literal` unions of allowed strings) are defined in `omnibase_spi`. No core protocol module defines one.

| Alias | Module | Values |
|---|---|---|
| `LiteralLogLevel` | `omnibase_spi.protocols.types.protocol_base_types` | `TRACE`, `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`, `FATAL` |
| `LiteralNodeType` | same | `COMPUTE`, `EFFECT`, `REDUCER`, `ORCHESTRATOR` |
| `LiteralHealthStatus` | same | `healthy`, `degraded`, `unhealthy`, `critical`, `unknown`, and others |
| `LiteralOperationStatus` | same | `success`, `failed`, `in_progress`, `cancelled`, `pending` |
| `LiteralValidationLevel` | same | `BASIC`, `STANDARD`, `COMPREHENSIVE`, `PARANOID` |
| `LiteralValidationSeverity` | same | `error`, `warning`, `info` |
| `LiteralServiceLifecycle` | `omnibase_spi.protocols.container.protocol_service_registry` | `singleton`, `transient`, `scoped`, `pooled`, `lazy`, `eager` |
| `LiteralInjectionScope` | same | `request`, `session`, `thread`, `process`, `global`, `custom` |
| `LiteralEventPriority` | `omnibase_spi.protocols.types.protocol_event_bus_types` | `low`, `normal`, `high`, `critical` |

A second, different `LiteralServiceLifecycle` (`singleton`, `transient`, `scoped`, `factory`) is defined in `omnibase_spi.protocols.types.protocol_container_types`, so check which module a signature imports it from.

Core protocols use enums from `omnibase_core.enums` instead. The two you meet in the service registry are `EnumServiceLifecycle` (`SINGLETON`, `TRANSIENT`, `SCOPED`, `POOLED`, `LAZY`, `EAGER`) and `EnumInjectionScope` (`REQUEST`, `SESSION`, `THREAD`, `PROCESS`, `GLOBAL`, `CUSTOM`). Both are `str` enums whose values are the lowercase strings in the spi aliases above.

## Service registry

`ProtocolServiceRegistry` (`omnibase_core/protocols/container/protocol_service_registry.py`) is the dependency-injection registry: it registers an implementation against an interface type and resolves instances by interface. Its registration and resolution methods, as defined:

```python
async def register_service(
    self,
    interface: type[TInterface],
    implementation: type[TImplementation],
    lifecycle: EnumServiceLifecycle,
    scope: EnumInjectionScope,
    configuration: dict[str, ContextValue] | None = None,
) -> UUID: ...

async def register_instance(
    self,
    interface: type[TInterface],
    instance: TInterface,
    scope: EnumInjectionScope = EnumInjectionScope.GLOBAL,
    metadata: dict[str, ContextValue] | None = None,
) -> UUID: ...

async def resolve_service(
    self,
    interface: type[TInterface],
    scope: EnumInjectionScope | None = None,
    context: dict[str, ContextValue] | None = None,
) -> TInterface: ...
```

The protocol also has `register_factory`, `unregister_service`, `resolve_named_service`, `resolve_all_services`, `try_resolve_service` (returns `None` instead of failing), registration lookups, `detect_circular_dependencies`, `get_dependency_graph`, health and status queries, and injection-scope management (`create_injection_scope`, `dispose_injection_scope`). A call with the core enums looks like this, where `impl_cls` is your implementation class:

```python
from omnibase_core.enums import EnumInjectionScope, EnumServiceLifecycle
from omnibase_core.protocols import ProtocolSecretService, ProtocolServiceRegistry


async def wire(registry: ProtocolServiceRegistry, impl_cls: type) -> ProtocolSecretService:
    await registry.register_service(
        interface=ProtocolSecretService,
        implementation=impl_cls,
        lifecycle=EnumServiceLifecycle.SINGLETON,
        scope=EnumInjectionScope.GLOBAL,
    )
    return await registry.resolve_service(ProtocolSecretService)
```

## Event bus

The core event bus is split by role. `ProtocolEventBus` (`omnibase_core/protocols/event_bus/protocol_event_bus.py`) combines three smaller protocols and adds three read-only properties, `adapter` (`ProtocolKafkaEventBusAdapter`), `environment` and `group`:

| Protocol | Module | Members |
|---|---|---|
| `ProtocolEventBusPublisher` | `protocol_event_bus_publisher.py` | `publish`, `publish_envelope`, `broadcast_to_environment`, `send_to_group` |
| `ProtocolEventBusSubscriber` | `protocol_event_bus_subscriber.py` | `subscribe`, `start_consuming` |
| `ProtocolEventBusLifecycle` | `protocol_event_bus_lifecycle.py` | `start`, `shutdown`, `close`, `health_check` |

The source says which to depend on: "Use ProtocolEventBusPublisher for publish-only components", the subscriber protocol for subscribe-only components, the lifecycle protocol for lifecycle management only, and "Use ProtocolEventBus only when you need all capabilities".

The publish and subscribe signatures:

```python
# ProtocolEventBusPublisher
async def publish(
    self,
    topic: str,
    key: bytes | None,
    value: bytes,
    headers: ProtocolEventBusHeaders | None = None,
) -> None: ...

# ProtocolEventBusSubscriber
async def subscribe(
    self,
    topic: str,
    node_identity: ProtocolNodeIdentity,
    on_message: Callable[[ProtocolEventMessage], Awaitable[None]],
    *,
    purpose: EnumConsumerGroupPurpose = EnumConsumerGroupPurpose.CONSUME,
) -> Callable[[], Awaitable[None]]: ...
```

`subscribe` returns an async function that unsubscribes. There is no group-id argument: the consumer group id is derived from `node_identity` in the format `{env}.{service}.{node_name}.{purpose}.{version}`. `ProtocolNodeIdentity` has the four string properties `env`, `service`, `node_name` and `version`. `purpose` is an `EnumConsumerGroupPurpose` (`CONSUME`, `INTROSPECTION`, `REPLAY`, `AUDIT`, `BACKFILL`, `CONTRACT_REGISTRY`). Each message the callback receives is a `ProtocolEventMessage`, with `topic`, `key`, `value` (bytes) and `headers` properties and `ack()` / `nack()` methods.

A subscribe-only component therefore needs only the subscriber protocol:

```python
from omnibase_core.protocols.event_bus import (
    ProtocolEventBusSubscriber,
    ProtocolEventMessage,
    ProtocolNodeIdentity,
)


async def listen(subscriber: ProtocolEventBusSubscriber, identity: ProtocolNodeIdentity) -> None:
    async def on_message(msg: ProtocolEventMessage) -> None:
        payload = msg.value  # bytes
        ...
        await msg.ack()

    unsubscribe = await subscriber.subscribe(
        "onex.evt.platform.node-heartbeat.v1", identity, on_message
    )
    ...
    await unsubscribe()
```

The `event_bus/` subpackage also defines `ProtocolEventBusBase`, `ProtocolSyncEventBus`, `ProtocolAsyncEventBus`, `ProtocolEventEnvelope`, `ProtocolEventBusHeaders`, `ProtocolEventBusRegistry`, `ProtocolEventBusLogEmitter`, `ProtocolFromEvent` and `ProtocolKafkaClient`. For how the bus is used across the platform, see [Event bus integration](../architecture/event-bus-integration.md).

## Type protocols

`omnibase_core/protocols/types/` holds small protocols that describe one capability of an object. Several are marker protocols: besides a method, they declare a sentinel attribute typed `Literal[True]`. Because a runtime-checkable `isinstance()` check looks for every declared member, an implementing class must set the marker attribute (for example `__omnibase_configurable_marker__ = True`) as well as provide the method.

| Protocol | Members |
|---|---|
| `ProtocolConfigurable` | `__omnibase_configurable_marker__`; `configure(self, **kwargs: ContextValue) -> None` |
| `ProtocolExecutable` | `__omnibase_executable_marker__`; `async execute(self) -> object` |
| `ProtocolIdentifiable` | `__omnibase_identifiable_marker__`; property `id -> UUID` |
| `ProtocolNameable` | `__omnibase_nameable_marker__`; property `name -> str` |
| `ProtocolMetadataProvider` | `__omnibase_metadata_provider_marker__`; `async get_metadata(self) -> dict[str, str \| int \| bool \| float]` |
| `ProtocolSupportedMetadataType` | `__omnibase_metadata_type_marker__`; `__str__`, `async validate_for_metadata(self) -> bool` |
| `ProtocolSerializable` | no marker; `model_dump(self)` returning a dict of JSON-compatible values |
| `ProtocolValidatable` | no marker; `async get_validation_context(self) -> dict[str, ContextValue]`, `async get_validation_id(self) -> UUID` |

The same subpackage also has node-shaped protocols (`ProtocolCompute`, `ProtocolEffect`, `ProtocolOrchestrator`, `ProtocolWorkflowReducer`, `ProtocolState`, `ProtocolNodeMetadata`, `ProtocolNodeMetadataBlock`, `ProtocolNodeResult`, `ProtocolAction`) and service and schema value protocols.

## Validation and schema protocols

`omnibase_core/protocols/validation/` covers protocol conformance and compliance checking. `ProtocolValidator` has a `strict_mode: bool` attribute and:

```python
async def validate_implementation(
    self, implementation: object, protocol: type[object]
) -> ProtocolValidationResult: ...
```

Alongside it are `ProtocolValidationResult`, `ProtocolValidationError`, `ProtocolValidationDecorator`, the compliance family (`ProtocolComplianceRule`, `ProtocolComplianceViolation`, `ProtocolComplianceReport`, `ProtocolComplianceValidator`, `ProtocolArchitectureCompliance`, `ProtocolONEXStandards`), `ProtocolQualityValidator`, and the contract-validation pipeline protocols.

`ProtocolSchemaLoader` (`omnibase_core/protocols/schema/protocol_schema_loader.py`) has three async methods: `load_onex_yaml(path: str) -> ProtocolNodeMetadataBlock`, `load_json_schema(path: str) -> ProtocolSchemaModel` and `load_schema_for_node(node: ProtocolNodeMetadataBlock) -> ProtocolSchemaModel`.

## protocol_core.py

`omnibase_core/protocols/protocol_core.py` contains one protocol, `ProtocolCanonicalSerializer`, for deterministic serialization used in hashing and content stamping. Its methods:

- `canonicalize_metadata_block(self, metadata_block: dict[str, object]) -> str`: serializes a metadata block with volatile fields (such as `hash` and `last_modified_at`) replaced by placeholders.
- `normalize_body(self, body: str) -> str`: strips trailing spaces, normalizes line endings to `\n` and ensures exactly one newline at the end.
- `canonicalize_for_hash(self, block, body, volatile_fields=("hash", "last_modified_at"), placeholder=None, **kwargs) -> str`: canonicalizes block and body together for hash computation.

`omnibase_spi` has its own `ProtocolCanonicalSerializer` in `protocols/core/protocol_canonical_serializer.py`.

## What you can rely on

- Every module-level `Protocol...` class in either package's `protocols/` tree is `@runtime_checkable`; `isinstance()` checks presence of members, not signatures.
- Core protocols use `omnibase_core.enums` for enumerated values; spi signatures may use `Literal...` aliases. Pass enum members to core protocols.
- A name defined in both packages is two definitions. Check the package your code imports.
- New general-purpose protocol interfaces belong in `omnibase_spi`; core holds what core itself consumes.

## Related pages

- [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md): the package layering and the core-resident protocol exception
- [omnibase_spi overview](../architecture/omnibase-spi-overview.md)
- [SPI protocol selection guide](omnibase-spi-protocol-selection-guide.md)
- [ONEX contract system](../architecture/onex-contract-system.md)
- [Node building overview](onex-node-building-overview.md)
- [Threading guide](onex-threading.md)
