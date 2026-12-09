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

ONEX components depend on interfaces, not on concrete classes. Those interfaces are Python `typing.Protocol` classes (structural types: any object with the right attributes and methods satisfies them, with no inheritance needed). This guide explains which package a protocol lives in, how to import it, and the signatures of two protocols most developers meet first: the service registry and the event bus.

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

Some protocol names exist in both packages (`ProtocolServiceRegistry`, `ProtocolCanonicalSerializer`, `ProtocolConfigurable` and others). They are separate definitions and are not guaranteed to match. The core `ProtocolServiceRegistry`, for example, takes enums where the spi one is typed with `Literal` aliases. Import the one your layer is allowed to see, and read its signature in that package.

## Importing a protocol

`omnibase_core.protocols` re-exports most core protocols from one place, loading each name lazily on first access:

```python
from omnibase_core.protocols import (
    ProtocolEventBus,
    ProtocolServiceRegistry,
    ProtocolConfigurable,
    ProtocolValidationResult,
)
```

In `omnibase_spi`, the package-level barrel `omnibase_spi/protocols/__init__.py` is marked deprecated and frozen ("No new symbols should be added. Import directly from submodules instead"). Import from the subpackage or module, for example `from omnibase_spi.protocols.types import LiteralLogLevel`.

For choosing among spi protocols, see the [SPI protocol selection guide](omnibase-spi-protocol-selection-guide.md) and the [SPI developer guide](omnibase-spi-developer-guide.md).

## Literal types and enums

The `Literal...` aliases (`typing.Literal` unions of allowed strings) are defined in `omnibase_spi`. No core protocol module defines one. Core protocols use enums from `omnibase_core.enums` instead. The two you meet in the service registry are `EnumServiceLifecycle` (`SINGLETON`, `TRANSIENT`, `SCOPED`, `POOLED`, `LAZY`, `EAGER`) and `EnumInjectionScope` (`REQUEST`, `SESSION`, `THREAD`, `PROCESS`, `GLOBAL`, `CUSTOM`). Both are `str` enums.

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

A call with the core enums looks like this, where `impl_cls` is your implementation class:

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

For how the bus is used across the platform, see [Event bus integration](../architecture/event-bus-integration.md).

## What you can rely on

- Every module-level `Protocol...` class in either package's `protocols/` tree is `@runtime_checkable`; `isinstance()` checks presence of members, not signatures.
- Core protocols use `omnibase_core.enums` for enumerated values; spi signatures may use `Literal...` aliases. Pass enum members to core protocols.
- A name defined in both packages is two definitions. Check the package your code imports.
- New general-purpose protocol interfaces belong in `omnibase_spi`; core holds what core itself consumes.

## Related pages

- [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md)
- [omnibase_spi overview](../architecture/omnibase-spi-overview.md)
- [SPI protocol selection guide](omnibase-spi-protocol-selection-guide.md)
- [ONEX contract system](../architecture/onex-contract-system.md)
- [Node building overview](onex-node-building-overview.md)
- [Threading guide](onex-threading.md)
