---
type: architecture
status: accepted
date: "2026-07-21"
title: "Event Bus Integration Guide"
topics: [omnibase-infra, event, bus, integration]
refs: []
summary: "Step-by-step instructions for integrating with the ONEX Event Bus, which offers Kafka for production and an in-memory implementation for development and testing. Covers configuration, publishing and subscribing, message categories, error handling, correlation ID tracking, and production deployment. For developers connecting services to the event bus."
---

# Event Bus Integration Guide

## What the event bus is

Nodes in the OmniNode platform communicate by publishing messages to an event bus and
subscribing to the topics they care about. The `omnibase_infra` package provides two
implementations of that bus:

| Bus | Module | Use |
|-----|--------|-----|
| `EventBusKafka` | `omnibase_infra.event_bus.event_bus_kafka` | A Kafka-compatible broker (Kafka or Redpanda), through `aiokafka`. Messages cross processes and hosts. |
| `EventBusInmemory` | `omnibase_infra.event_bus.event_bus_inmemory` | One process, no broker. For local work and tests. It is a thin subclass of the in-memory bus in `omnibase_core.event_bus.event_bus_inmemory`. |

Both expose the same calls (`start`, `publish`, `subscribe`, `health_check`, `close`), so code
written against one runs on the other.

**Who this page is for.** Most code never touches the bus directly. A node declares the topics it
publishes and subscribes to in its `contract.yaml`, and the runtime resolves those topics and
wires the bus (see [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
and [How OmniNode works](../guides/how-omninode-works.md)). A node takes its topics from its
contract and does not need to spell them. This page is for people who work one layer down:
runtime and adapter authors, and anyone writing a test or a tool that drives a bus directly.

## How the runtime picks a bus

The runtime chooses one bus when it starts. One function, `resolve_bus_type` in
`omnibase_infra.backends.auto_configure`, decides, in this order: an explicit argument, then the
`event_bus.type` field of the runtime configuration, then a probe of the broker. The probe is
reached only by callers that pass no configuration. With no runtime configuration at all, the
default configuration that ships with `omnibase_infra` selects the in-memory bus.

`KAFKA_BOOTSTRAP_SERVERS` does not choose the bus. It supplies the broker address once Kafka has
been chosen, and the runtime refuses to start on Kafka without it. `ONEX_EVENT_BUS_TYPE` is
ignored and logs a warning. The `onex delegate` command takes `--bus inmemory` or `--bus kafka` as
its explicit argument.

## Creating a bus directly

`EventBusKafka` has four factories and a plain constructor:

| Call | What it does |
|------|--------------|
| `EventBusKafka.default()` | Default configuration with environment overrides applied. The default broker address is the local endpoint default, `localhost:19092`, unless `KAFKA_BOOTSTRAP_SERVERS` overrides it. |
| `EventBusKafka.from_config(config)` | From a `ModelKafkaEventBusConfig`. |
| `EventBusKafka.from_yaml(path)` | From a YAML file, with environment overrides applied. |
| `EventBusKafka.from_bootstrap("host:port")` | Default configuration with the broker address replaced by the argument. |
| `EventBusKafka(config=None)` | Same as `default()` when no config is passed. |

The configuration model is `ModelKafkaEventBusConfig`, exported from
`omnibase_infra.event_bus.models`. Note that constructing it directly without a
`bootstrap_servers` value reads `KAFKA_BOOTSTRAP_SERVERS` from the environment and raises
`KeyError` when it is unset; there is no localhost fallback on that path.

```python
from omnibase_infra.event_bus.event_bus_kafka import EventBusKafka
from omnibase_infra.event_bus.models import ModelKafkaEventBusConfig

config = ModelKafkaEventBusConfig(bootstrap_servers="kafka:9092", environment="dev")
bus = EventBusKafka.from_config(config)
await bus.start()
```

The in-memory bus takes plain arguments:

```python
from omnibase_infra.event_bus.event_bus_inmemory import EventBusInmemory

bus = EventBusInmemory(environment="local", group="default", max_history=1000,
                       circuit_breaker_threshold=5)
await bus.start()
```

`EventBusInmemory` is also exported from `omnibase_infra.event_bus`. `EventBusKafka` is not in
that package's exports; import it from its module as above.

## Configuration

`ModelKafkaEventBusConfig.apply_environment_overrides()` reads one environment variable per
setting. The ones most readers need:

| Variable | Default | Range | Meaning |
|----------|---------|-------|---------|
| `KAFKA_BOOTSTRAP_SERVERS` | see above | | Broker addresses, comma-separated |
| `KAFKA_ENVIRONMENT` | `local` | | Environment label reported by the bus |
| `KAFKA_TIMEOUT_SECONDS` | `30` | 1-300 | Timeout for broker operations |
| `KAFKA_MAX_RETRY_ATTEMPTS` | `3` | 0-10 | Publish retries |
| `KAFKA_RETRY_BACKOFF_BASE` | `1.0` | 0.001-60.0 | Base delay for publish retries, seconds |
| `KAFKA_CIRCUIT_BREAKER_THRESHOLD` | `5` | 1-100 | Consecutive failures before the circuit opens |
| `KAFKA_CIRCUIT_BREAKER_RESET_TIMEOUT` | `30.0` | 0.01-3600.0 | Seconds before an open circuit is tried again |
| `KAFKA_CONSUMER_SLEEP_INTERVAL` | `0.1` | 0.01-10.0 | Pause between poll iterations, seconds |
| `KAFKA_AUTO_OFFSET_RESET` | `latest` | `earliest`, `latest` | Where a new consumer group starts |
| `KAFKA_ENABLE_AUTO_COMMIT` | `true` | | Auto-commit consumer offsets |
| `KAFKA_ACKS` | `all` | | Producer acknowledgement level |
| `KAFKA_ENABLE_IDEMPOTENCE` | `true` | | Idempotent producer |
| `KAFKA_SESSION_TIMEOUT_MS` | `45000` | 6000-300000 | Consumer session timeout |
| `KAFKA_HEARTBEAT_INTERVAL_MS` | `15000` | 1000-60000 | Consumer heartbeat interval |
| `KAFKA_MAX_POLL_INTERVAL_MS` | `1800000` | 10000-3600000 | Longest gap between polls |
| `KAFKA_MAX_REQUEST_SIZE` | `1048588` | 1 KB-50 MB | Largest producer request |
| `KAFKA_MAX_PARTITION_FETCH_BYTES` | `262144` | 16 KiB-50 MB | Largest fetch per partition |
| `KAFKA_DEAD_LETTER_TOPIC` | unset | | Fixed dead-letter topic (see below) |
| `KAFKA_INSTANCE_ID` | unset | | Appended as `.__i.{id}` to consumer group ids, so each container gets its own group |

The others cover the broker API version (`KAFKA_API_VERSION`), reconnect backoff
(`KAFKA_RECONNECT_BACKOFF_MS`, `KAFKA_RECONNECT_BACKOFF_MAX_MS`) and authentication
(`KAFKA_SECURITY_PROTOCOL`, default `PLAINTEXT`; `KAFKA_SASL_*`; `KAFKA_SSL_CA_FILE`;
`KAFKA_MSK_REGION`). The full list is in `apply_environment_overrides` in
`event_bus/models/config/model_kafka_event_bus_config.py`.

There is no bus-wide consumer group setting for Kafka. Group ids are set per subscription (next
section).

## Publishing

```python
receipt = await bus.publish(topic, key, value, headers=None)
```

`publish(topic: str, key: bytes | None, value: bytes, headers: ModelEventHeaders | None = None)`
returns a `ModelPublishReceipt` holding the partition and offset the broker assigned. The key
decides the partition, so messages with the same key keep their order.

A receipt says the broker accepted the record. It is not, by itself, a claim that the record is
durable. A caller that needs that claim passes the receipt to a confirmation strategy in
`omnibase_infra.event_bus.confirmation`, which reads the record back.

`publish` raises `InfraUnavailableError` if `start()` has not been called, and
`InfraConnectionError` if every retry fails. Retries wait `retry_backoff_base * 2**attempt`
seconds, multiplied by a random factor between 0.5 and 1.5.

`publish` also checks the topic name against the five-segment format described under
[Topic names](#topic-names). `ONEX_TOPIC_ENFORCEMENT_MODE` sets what happens on a mismatch:
`warn` (the default) logs it, `reject` raises `ProtocolConfigurationError`, and `off` skips the
check.

When `headers` is omitted, the bus builds a `ModelEventHeaders` itself. The headers model carries
`correlation_id`, `message_id`, `parent_message_id`, `timestamp`, `source`, `event_type`,
`schema_version`, tracing ids, `priority`, `partition_key`, message-level `retry_count` and
`max_retries`, `ttl_seconds` and `idempotency_key`. Message-level retry counts are separate from
the bus-level `KAFKA_MAX_RETRY_ATTEMPTS`.

### Publishing from a handler

A handler that needs to publish an event goes through `ProtocolEventPublisher` rather than
calling `bus.publish` (see the [canonical publish interface ADR](../reference/omnibase-infra-adr-canonical-publish-interface-policy.md)).
The Kafka implementation is `AdapterProtocolEventPublisherKafka`, exported from
`omnibase_infra.event_bus.adapters`:

```python
def __init__(
    self,
    container: ModelONEXContainer,
    bus: EventBusKafka | None = None,
    service_name: str = "kafka-publisher",
    instance_id: str | None = None,
) -> None
```

Its `publish(event_type, payload, correlation_id=None, causation_id=None, metadata=None,
topic=None, partition_key=None) -> bool` wraps the payload in a `ModelEventEnvelope`, stamps the
same correlation id on the envelope and on the message header, and returns `False` instead of
raising when the publish fails. It still raises `InfraUnavailableError` once it has been closed.
The adapter has no circuit breaker of its own; it relies on the bus's.
`get_metrics()`, `reset_metrics()` and `close(timeout_seconds=...)` complete the interface.

## Subscribing

```python
async def subscribe(
    self,
    topic: str,
    node_identity: ModelNodeIdentity | None = None,
    on_message: Callable[[ModelEventMessage], Awaitable[None]] | None = None,
    *,
    group_id: str | None = None,
    purpose: EnumConsumerGroupPurpose = EnumConsumerGroupPurpose.CONSUME,
    required_for_readiness: bool = False,
    auto_offset_reset: str | None = None,
) -> ModelSubscriptionHandle
```

The consumer group comes from one of two places:

- an explicit `group_id`, or
- a `ModelNodeIdentity(env, service, node_name, version)` (from `omnibase_infra.models`), from
  which the bus derives `{env}.{service}.{node_name}.{purpose}.{version}`. `purpose` is an
  `EnumConsumerGroupPurpose` (`CONSUME`, `INTROSPECTION`, `REPLAY`, `AUDIT`, `BACKFILL`,
  `CONTRACT_REGISTRY`).

The call raises `ValueError` when neither is given or `on_message` is missing. The second
positional argument is the node identity, so pass a group name as `group_id=` by keyword. The
naming rule is recorded in the [consumer group naming ADR](../reference/omnibase-infra-adr-consumer-group-naming.md).

```python
from omnibase_infra.models import ModelNodeIdentity

identity = ModelNodeIdentity(env="dev", service="my-service",
                             node_name="event-processor", version="v1")

async def handler(msg):
    print(msg.topic, msg.value)

handle = await bus.subscribe("onex.evt.platform.node-heartbeat.v1", identity, handler)
# or: await bus.subscribe(topic, group_id="my-group", on_message=handler)
```

The returned `ModelSubscriptionHandle` has `pause`, `drain` and `stop`; `await handle()` stops
it. Each message arrives as a `ModelEventMessage` with `topic`, `key`, `value`, `headers`,
`offset` and `partition`. Several callbacks may subscribe to one topic; each receives every
message. `required_for_readiness=True` makes the runtime report not-ready until that subscription
has partitions assigned. The in-memory bus has the same `subscribe` signature and handle, without
`auto_offset_reset`.

## Topic names

Topics on the wire are realm-agnostic: `onex.<kind>.<producer>.<event-name>.v<n>`, for example
`onex.evt.platform.node-heartbeat.v1`. `kind` is one of `evt`, `cmd`, `intent`, `snapshot` or
`dlq`. Environment prefixes such as `dev.` do not appear on the wire; environments are kept apart
by running separate brokers (`event_bus/topic_constants.py`). The full rules are in
[Topic naming standard](../reference/onex-topic-taxonomy.md) and the
[omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md).

`EnumMessageCategory` (from `omnibase_infra.enums`, a re-export of the core enum) maps a topic to
`EVENT`, `COMMAND` or `INTENT`: `EnumMessageCategory.from_topic("onex.evt.platform.node-heartbeat.v1")`
returns `EVENT`, and it returns `None` for a topic it cannot classify.

## Failure handling

**Circuit breaker.** After `circuit_breaker_threshold` consecutive broker failures (default 5)
the circuit opens and calls fail fast until `circuit_breaker_reset_timeout` (default 30 s)
passes. See [the ONEX circuit breaker pattern](onex-circuit-breaker-pattern.md).

**Dead-letter queue.** When a subscriber callback keeps failing (once its retries are used up) or
runs past its dispatch deadline, the bus can quarantine the message, with failure details, on a
dead-letter topic and counts it in `dlq_metrics`. The topic is `KAFKA_DEAD_LETTER_TOPIC` when
that is set; otherwise it is derived from the category of the original topic, for example
`onex.dlq.omnibase-infra.events.v1`. Deriving a dead-letter topic
from a topic that is already a dead-letter topic raises `DlqTopicFixedPointError`, so a failure on
a dead-letter topic is not routed to another one. `register_dlq_callback` adds an
alerting hook. The message shape is in [DLQ message format](dlq-message-format.md) and replay is
in the [DLQ replay runbook](../runbooks/omnibase-infra-dlq-replay.md).

**Errors.** The bus raises the infrastructure error types from `omnibase_infra.errors`:
`InfraConnectionError`, `InfraTimeoutError`, `InfraUnavailableError` and
`ProtocolConfigurationError`. See [error handling best practices](../guides/onex-error-handling-best-practices.md).

## Health

`await bus.health_check()` returns a dictionary with `healthy`, `degraded`, `started`,
`environment`, `bootstrap_servers` (with credentials removed), `circuit_state` (`"open"` or
`"closed"`), `subscriber_count`, `topic_count`, `consumer_count` and `dispatch_deadline`.
`healthy` is true only when the bus is started, the producer is open and the dispatch-deadline
status is not `unhealthy` (it becomes unhealthy when too many abandoned dispatches are still
running). `get_readiness_status()` reports per-topic partition assignment for the
runtime's readiness check.

The in-memory bus adds debugging calls inherited from the core bus: `get_event_history`,
`clear_event_history`, `get_subscriber_count`, `get_topics`, `get_topic_offset`,
`reset_subscriber_circuit` and `get_circuit_breaker_status`.

## Limits

- Kafka is required infrastructure for a multi-process deployment
  ([ADR](../reference/omnibase-infra-adr-kafka-required-infrastructure.md)); the in-memory bus
  does not cross process boundaries.
- A publish receipt is not a durability guarantee without a confirmation strategy.

## Related

- [Message dispatch engine](message-dispatch-engine.md)
- [Correlation id tracking](omnibase-infra-correlation-id-tracking.md)
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md)
- [Async and thread safety](omnibase-infra-async-thread-safety.md)
- [Topic catalog architecture](topic-catalog-architecture.md)
