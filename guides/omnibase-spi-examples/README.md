<!-- Migrated from omnibase_spi:docs/examples/README.md on 2026-09-01 -->

# Omnibase SPI usage examples

## What this page covers

`omnibase_spi` is OmniNode's Service Provider Interface package: a set of Python
`typing.Protocol` classes under `omnibase_spi.protocols` that describe what a
logger, a service registry, an event bus, a schema registry and so on must offer.
The protocols in `omnibase_spi.protocols` are interfaces only: none has an
implementation in this package, and no function in it builds one. (The package
also carries Pydantic contract models under `omnibase_spi.contracts`, which these
examples do not use.)

Each example is an `async` function that receives an implementation object that
already exists; how you construct it depends on the implementation and is not part
of the SPI. (Helpers such as `get_kafka_adapter()` that appear in some SPI
docstrings are illustrations, not functions the package provides.) Signatures are
copied from `src/omnibase_spi/protocols/` in the `omnibase_spi` repository, whose
generated `docs/api-reference/*.md` files index the same surface.

- Every protocol here is `@runtime_checkable`, so `isinstance(obj, ProtocolLogger)`
  works; the check looks at member names only, not signatures.
- `ContextValue` (in `omnibase_spi.protocols.types.protocol_core_types`) is itself a
  protocol, `ProtocolContextValue`, so a strict type checker expects the values of a
  `dict[str, ContextValue]` to satisfy it. The examples take such dictionaries as
  parameters rather than building them inline.
- Topic, subject and event-type strings such as `user-events` or
  `omninode.codegen.request.validate.v1.dlq` are copied from the SPI docstrings to
  show argument shapes. Topic names on the ONEX bus follow the five-segment format
  in [ONEX naming conventions](../../reference/onex-naming-conventions.md#topic-naming).

| Protocol | Import from | Source file under `src/omnibase_spi/protocols/` |
|---|---|---|
| `ProtocolServiceRegistry` | `omnibase_spi.protocols.container` | `container/protocol_service_registry.py` |
| `ProtocolLogger` | `omnibase_spi.protocols.core` | `core/protocol_logger.py` |
| `ProtocolWorkflowManageable` | `omnibase_spi.protocols.workflow_orchestration` | `workflow_orchestration/protocol_workflow_manageable.py` |
| `ProtocolEventBusBase` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_event_bus_mixin.py` |
| `ProtocolEventMessage` | `omnibase_spi.protocols.event_bus` | `types/protocol_event_bus_types.py` |
| `ProtocolKafkaAdapter` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_kafka_adapter.py` |
| `ProtocolEventPublisher` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_event_publisher.py` |
| `ProtocolDLQHandler` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_dlq_handler.py` |
| `ProtocolSchemaRegistry` | `omnibase_spi.protocols.event_bus` | `event_bus/protocol_schema_registry.py` |
| `ProtocolHealthMonitor` | `omnibase_spi.protocols.core` | `core/protocol_health_monitor.py` |
| `ProtocolMCPRegistry` | `omnibase_spi.protocols.mcp` | `mcp/protocol_mcp_registry.py` |
| `ProtocolKeyValueStore`, `ProtocolMemoryCache` | `omnibase_spi.protocols.memory` | `memory/protocol_memory_base.py`, `memory/protocol_memory_streaming.py` |
| `ProtocolInputValidator` | `omnibase_spi.protocols.schema` | `schema/protocol_input_validator.py` |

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

## Workflow lifecycle

`ProtocolWorkflowManageable` manages workflow instances, each identified by a
`workflow_type` string and an `instance_id` UUID. `start_workflow_execution` returns
`bool`, not a workflow object, and `get_workflow_state` returns a plain string of
type `LiteralWorkflowState` (for example `"pending"`, `"running"`, `"paused"`,
`"completed"`, `"failed"`, `"cancelled"`).

```python
from uuid import uuid4

from omnibase_spi.protocols.types.protocol_core_types import ContextValue
from omnibase_spi.protocols.workflow_orchestration import ProtocolWorkflowManageable

async def start_and_check(
    workflows: ProtocolWorkflowManageable,
    execution_context: dict[str, ContextValue],
) -> str:
    instance_id = uuid4()
    started: bool = await workflows.start_workflow_execution(
        "order-processing", instance_id, execution_context
    )
    if not started:
        return "failed"
    return await workflows.get_workflow_state("order-processing", instance_id)
```

Related methods: `create_workflow_instance`, `pause_workflow_execution`,
`resume_workflow_execution`, `terminate_workflow_execution` and
`get_workflow_snapshot`.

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
offset. There is no `nack`. The Kafka adapter's `subscribe` delivers these
messages (next section).

```python
from omnibase_spi.protocols.event_bus import ProtocolEventMessage

async def handle_message(msg: ProtocolEventMessage) -> None:
    print(msg.topic, msg.headers.event_type, msg.headers.correlation_id)
    # ... process msg.value (bytes) ...
    await msg.ack()
```

## Kafka adapter

`ProtocolKafkaAdapter` exposes its configuration as properties (`bootstrap_servers`,
`environment`, `group`, `config`, `kafka_config`) and four async methods.
`build_topic_name(topic)` returns the canonical topic name with no environment
prefix; `environment` is used for consumer-group naming and metadata, not for topic
names. `subscribe` returns an async callable that unsubscribes.

```python
from omnibase_core.types import JsonType
from omnibase_spi.protocols.event_bus import ProtocolKafkaAdapter

async def kafka_examples(adapter: ProtocolKafkaAdapter, headers: JsonType) -> None:
    print(adapter.bootstrap_servers, adapter.environment, adapter.group)
    topic = await adapter.build_topic_name("user-events")
    await adapter.publish(topic=topic, key=b"user:123", value=b"{}", headers=headers)
    unsubscribe = await adapter.subscribe(
        topic=topic, group_id="my-consumer-group", on_message=handle_message
    )  # handle_message from the previous example
    await unsubscribe()
    await adapter.close(timeout_seconds=30.0)
```

## Event publisher

`ProtocolEventPublisher` is the publishing contract with retries, a circuit breaker
and dead-letter routing. It has `publish`, `get_metrics` and `close`; there is no
batch method. `publish` returns `True` on success and `False` otherwise; the
docstring says it raises `RuntimeError` when the circuit breaker is open. When
`topic` is `None`, the implementation derives the topic from `event_type`.

```python
from omnibase_spi.protocols.event_bus import ProtocolEventPublisher

async def publish_example(publisher: ProtocolEventPublisher) -> None:
    ok: bool = await publisher.publish(
        event_type="omninode.my_domain.event.something_happened.v1",
        payload={"entity_id": "file.py", "quality_score": 0.87},
        correlation_id="request-123",   # str | None
        partition_key="file.py",        # same key, same partition
    )
    metrics = await publisher.get_metrics()  # JsonType
    print(ok, metrics["events_published"])
    await publisher.close()
```

The full `publish` signature is `publish(event_type, payload, correlation_id=None,
causation_id=None, metadata=None, topic=None, partition_key=None) -> bool`.

## Dead letter queue handler

`ProtocolDLQHandler` monitors and reprocesses dead-letter topics (the docstring
describes them as topics matching `*.dlq`). Its five methods are `start()`,
`stop(timeout_seconds=None)`, `reprocess_dlq(dlq_topic, limit=None)`,
`get_metrics()` and `get_dlq_summary()`; the last three return `JsonType`
dictionaries whose keys are listed in the docstrings.

```python
from omnibase_spi.protocols.event_bus import ProtocolDLQHandler

async def dlq_example(handler: ProtocolDLQHandler) -> None:
    await handler.start()
    summary = await handler.get_dlq_summary()
    print(summary["alert_status"], summary["total_messages"])
    results = await handler.reprocess_dlq(
        dlq_topic="omninode.codegen.request.validate.v1.dlq", limit=100
    )
    print(results["messages_reprocessed"], results["messages_failed"])
    await handler.stop()
```

## Schema registry

`ProtocolSchemaRegistry` registers and looks up schemas by subject (the docstring's
convention is `{topic}-{key|value}`) and validates event data. `schema_type` is
required, `validate_event` returns a tuple, and there is no compatibility-check or
version-listing method.

```python
from omnibase_core.types import JsonType
from omnibase_spi.protocols.event_bus import ProtocolSchemaRegistry

async def schema_example(registry: ProtocolSchemaRegistry, event_data: JsonType) -> None:
    subject = "omninode.codegen.request.validate.v1-value"
    schema: JsonType = {
        "type": "object",
        "properties": {"code_content": {"type": "string"}},
        "required": ["code_content"],
    }
    schema_id: int = await registry.register_schema(subject, schema, "JSON")
    latest = await registry.get_schema(subject, "latest")  # JsonType | None
    is_valid, error = await registry.validate_event(subject, event_data)
    if not is_valid:
        print(f"invalid: {error}")
    await registry.close()
```

## Health monitor

`ProtocolHealthMonitor` reports health as `LiteralHealthStatus` strings
(`"healthy"`, `"degraded"`, `"unhealthy"`, `"critical"`, `"unknown"` and others).
`perform_health_check` takes a level (`"quick"`, `"basic"`, `"standard"`,
`"thorough"`, `"comprehensive"`) and a list of dimensions (`"availability"`,
`"performance"`, `"functionality"`, `"data_integrity"`, `"security"`).

```python
from omnibase_spi.protocols.core import ProtocolHealthMonitor

async def health_example(monitor: ProtocolHealthMonitor) -> bool:
    status = await monitor.get_current_health_status()
    if status != "healthy":
        check = await monitor.perform_health_check(
            level="standard", dimensions=["availability", "performance"]
        )
        print(check.overall_status, check.individual_checks, check.recommendations)
    metrics = await monitor.get_health_metrics()
    print(metrics.response_time_ms, metrics.error_rate_percent)
    return status == "healthy"
```

It also has `start_monitoring`, `stop_monitoring`, `get_health_history` and
`get_aggregated_health_status`, but no method for recording custom metrics.

## MCP registry

`ProtocolMCPRegistry` coordinates MCP (Model Context Protocol) subsystems and routes
tool calls to them. In `execute_tool`, `timeout_seconds` and `preferred_subsystem`
have no defaults, so pass them explicitly (`None` is allowed).

```python
from uuid import uuid4

from omnibase_spi.protocols.mcp import ProtocolMCPRegistry
from omnibase_spi.protocols.types.protocol_core_types import ContextValue

async def mcp_example(
    registry: ProtocolMCPRegistry, parameters: dict[str, ContextValue]
) -> dict[str, ContextValue]:
    tools = await registry.discover_tools(tool_type=None, tags=None, subsystem_id=None)
    print([tool.name for tool in tools])
    return await registry.execute_tool(
        tool_name="text_generation",
        parameters=parameters,
        correlation_id=uuid4(),
        timeout_seconds=30,
        preferred_subsystem=None,
    )
```

`register_subsystem(subsystem_metadata, tools, api_key, configuration)` takes a
`ProtocolMCPSubsystemMetadata`, a list of `ProtocolMCPToolDefinition` objects and an
API key, and returns a registration id; `configuration` has no default either.

## Memory

In `omnibase_spi` the memory domain is split into focused protocols and has no
`ProtocolMemoryBase` (the `omnimemory` package defines a protocol of that name
itself). `ProtocolKeyValueStore` is the shared key-value shape, and
`ProtocolMemoryCache` handles caching by memory id.

```python
from uuid import UUID

from omnibase_spi.protocols.memory import ProtocolKeyValueStore, ProtocolMemoryCache

async def memory_example(
    store: ProtocolKeyValueStore, cache: ProtocolMemoryCache, memory_id: UUID
) -> None:
    if store.has_key("user:12345"):            # synchronous
        value = await store.get_value("user:12345")  # str | None
        print(value, store.keys())
    metadata = await cache.cache_memory(
        memory_id=memory_id, cache_ttl_seconds=86400, cache_level="hot"
    )
    print(metadata.metadata_keys())
```

`cache_memory`, `invalidate_cache`, `warm_cache` and `get_cache_stats` each accept
an optional `security_context` and return a `ProtocolMemoryMetadata`. The
[Memory Protocols Guide](../omnibase-spi-memory-protocols-guide.md) covers the rest
of the memory surface.

## Input validation

`ProtocolInputValidator.validate_string` takes all five arguments without defaults
and returns a `ProtocolValidationResult` with `is_valid`, `errors` and `warnings`.
Each error has `error_type`, `message`, `context` and `severity`.

```python
from omnibase_spi.protocols.schema import ProtocolInputValidator

async def validate_name(validator: ProtocolInputValidator, name: str) -> bool:
    result = await validator.validate_string(
        value=name, min_length=1, max_length=254, pattern=None, allow_empty=False
    )
    for error in result.errors:
        print(error.error_type, error.message)
    return result.is_valid
```

## Where implementations live

The SPI protocols have no implementations in `omnibase_spi`. One concrete example: `omnibase_infra` provides
`AdapterProtocolEventPublisherKafka` (`omnibase_infra.event_bus.adapters`), which
implements `ProtocolEventPublisher` over its Kafka event bus, and
`AdapterProtocolEventPublisherInmemory` (`omnibase_infra.event_bus.testing`) for
tests. Its `ModelEventMessage` (`omnibase_infra.event_bus`) is a Pydantic model with
the `ProtocolEventMessage` attributes and an `ack()` method.

## Related pages

- [Implementation Examples](../omnibase-spi-implementation-examples.md): implementing SPI protocols
- [Memory Protocols Guide](../omnibase-spi-memory-protocols-guide.md): the memory protocol family
- [SPI Developer Guide](../omnibase-spi-developer-guide.md): development workflow for SPI protocols
