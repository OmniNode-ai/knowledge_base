<!-- Migrated from omnibase_spi:docs/examples/README.md on 2026-09-01 -->

# Omnibase SPI usage examples

## What this page covers

This page shows short examples of calling protocols from `omnibase_spi.protocols`,
the interfaces that describe what a logger, a service registry or an event bus must
offer.

Each example is an `async` function that receives an implementation object that
already exists; how you construct it depends on the implementation and is not part
of the SPI. (Helpers such as `get_kafka_adapter()` that appear in some SPI
docstrings are illustrations, not functions the package provides.) Signatures are
copied from `src/omnibase_spi/protocols/` in the `omnibase_spi` repository, whose
generated `docs/api-reference/*.md` files index the same surface.

Every protocol here is `@runtime_checkable`, so `isinstance(obj, ProtocolLogger)`
works; the check looks at member names only, not signatures.

| Protocol | Import from | Source file under `src/omnibase_spi/protocols/` |
|---|---|---|
| `ProtocolServiceRegistry` | `omnibase_spi.protocols.container` | `container/protocol_service_registry.py` |
| `ProtocolLogger` | `omnibase_spi.protocols.core` | `core/protocol_logger.py` |
| `ProtocolEventBusBase` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_event_bus_mixin.py` |
| `ProtocolEventMessage` | `omnibase_spi.protocols.event_bus` | `types/protocol_event_bus_types.py` |

## Service registry

`ProtocolServiceRegistry` is the dependency-injection container contract.
`register_service` takes an interface type and an implementation type and returns a
registration id; `resolve_service` returns an instance of the interface.
`lifecycle` is one of `"singleton"`, `"transient"`, `"scoped"`, `"pooled"`,
`"lazy"`, `"eager"`; `scope` is one of `"request"`, `"session"`, `"thread"`,
`"process"`, `"global"`, `"custom"`.

```python
from omnibase_spi.protocols.container import ProtocolServiceRegistry
from omnibase_spi.protocols.core import ProtocolLogger

async def register_and_resolve_logger(
    registry: ProtocolServiceRegistry,
    logger_cls: type[ProtocolLogger],
) -> ProtocolLogger:
    registration_id: str = await registry.register_service(
        interface=ProtocolLogger, implementation=logger_cls,
        lifecycle="singleton", scope="global",
    )
    return await registry.resolve_service(ProtocolLogger)  # scope=None, context=None
```

It also has `register_instance`, `unregister_service`, `resolve_named_service`
and `get_registration`.

## Logger

`ProtocolLogger` has three async methods: `emit(level, message, correlation_id,
context=None)`, `log(entry)` and `is_level_enabled(level)`. `level` is a
`LiteralLogLevel`: `"TRACE"`, `"DEBUG"`, `"INFO"`, `"WARNING"`, `"ERROR"`,
`"CRITICAL"` or `"FATAL"`.

```python
from uuid import UUID

from omnibase_spi.protocols.core import ProtocolLogger
from omnibase_spi.protocols.types import ProtocolLogEntry

async def log_examples(
    logger: ProtocolLogger, correlation_id: UUID, entry: ProtocolLogEntry
) -> None:
    if await logger.is_level_enabled("DEBUG"):
        await logger.emit("DEBUG", "cache warmed", correlation_id)
    await logger.log(entry)  # one complete entry object
```

`log` takes one `ProtocolLogEntry` (attributes `level`, `message`,
`correlation_id`, `timestamp`, `context`), not a level and a message.

## Event bus

`ProtocolEventBusBase` supports two styles of messaging:

- `publish(event)` takes one object that satisfies `ProtocolEventMessage`. There is
  no `topic=`/`key=`/`value=` form of `publish` on this protocol.
- `publish_envelope(envelope, topic)`, `subscribe(topic, handler)`,
  `start_consuming(timeout_seconds=None)` and `stop_consuming(timeout_seconds=None)`
  work with `ModelEnvelope` from `omnibase_core.models.common`.

`health_check()` returns a `JsonType` dictionary; the docstring names `healthy`,
`latency_ms`, `details` and `last_error` as its keys.

```python
from collections.abc import Awaitable, Callable
from uuid import uuid4

from omnibase_core.models.common import ModelEnvelope
from omnibase_spi.protocols.event_bus import ProtocolEventBusBase, ProtocolEventMessage

async def bus_examples(
    bus: ProtocolEventBusBase,
    event: ProtocolEventMessage,
    handler: Callable[[ModelEnvelope], Awaitable[None]],
) -> None:
    await bus.publish(event)
    envelope = ModelEnvelope.create_root(correlation_id=uuid4(), entity_id="node-123")
    await bus.publish_envelope(envelope, topic="onex.evt.omnimemory.intent-stored.v1")
    await bus.subscribe("onex.evt.omnimemory.intent-stored.v1", handler)
    await bus.start_consuming(timeout_seconds=30.0)  # None runs until stopped
    await bus.stop_consuming()
```

`ModelEnvelope` is a frozen Pydantic model with `message_id`, `correlation_id`,
`causation_id`, `emitted_at` and `entity_id`, and it forbids extra fields. It
carries tracing and partitioning data, not an event payload. `create_child()`
returns an envelope with the same `correlation_id` whose `causation_id` is the
parent's `message_id`.

To obtain a bus, the SPI defines `ProtocolEventBusProvider` with
`get_event_bus(environment=None, group=None)`, `create_event_bus(environment, group,
config=None)` and `close_all(timeout_seconds=None)`; both factory methods return
`ProtocolEventBusBase`.

### Event messages and acknowledgement

`ProtocolEventMessage` is a protocol, so it cannot be instantiated; use a class from
an implementation that satisfies it. It has the attributes `topic`, `key` (`bytes |
None`), `value` (`bytes`), `headers` (a `ProtocolEventHeaders` with fields such as
`event_type`, `correlation_id`, `message_id`, `source` and `content_type`),
`offset` and `partition`, and one method, `async ack()`, which commits the consumer
offset. There is no `nack`.

```python
from omnibase_spi.protocols.event_bus import ProtocolEventMessage

async def handle_message(msg: ProtocolEventMessage) -> None:
    print(msg.topic, msg.headers.event_type, msg.headers.correlation_id)
    # ... process msg.value (bytes) ...
    await msg.ack()
```

## Where implementations live

`omnibase_infra` provides `AdapterProtocolEventPublisherKafka`
(`omnibase_infra.event_bus.adapters`), which implements `ProtocolEventPublisher`
over its Kafka event bus, and `AdapterProtocolEventPublisherInmemory`
(`omnibase_infra.event_bus.testing`) for tests. Its `ModelEventMessage`
(`omnibase_infra.event_bus`) is a Pydantic model with the `ProtocolEventMessage`
attributes and an `ack()` method.

## Related pages

- [ONEX naming conventions](../../reference/onex-naming-conventions.md#topic-naming)
- [Implementation Examples](../omnibase-spi-implementation-examples.md)
- [Memory Protocols Guide](../omnibase-spi-memory-protocols-guide.md)
- [SPI Developer Guide](../omnibase-spi-developer-guide.md)
