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

The `omnibase_infra` package provides two implementations of the ONEX event bus.
`EventBusKafka` talks to a Kafka-compatible broker (Kafka or Redpanda) through `aiokafka`.
`EventBusInmemory` runs inside one process with no broker; it is a thin subclass of the in-memory
bus in `omnibase_core`. Both expose `start`, `publish`, `subscribe`, `health_check` and `close`.

A node declares the topics it publishes and subscribes to in its `contract.yaml`, and the runtime
resolves those topics and wires the bus (see
[Repository map and runtime concepts](repository-map-and-runtime-concepts.md) and
[How OmniNode works](../guides/how-omninode-works.md)). This page is for readers who drive a bus
directly: runtime and adapter authors, and anyone writing a test or a tool against a bus.

## How it works

1. **Create a bus.** `EventBusKafka.from_config(config)` builds a Kafka bus from a
   `ModelKafkaEventBusConfig`, which is exported from `omnibase_infra.event_bus.models`.
   `EventBusKafka.default()` uses the default configuration with environment overrides applied;
   its broker address is `localhost:19092` unless `KAFKA_BOOTSTRAP_SERVERS` overrides it.
   Constructing `ModelKafkaEventBusConfig` directly without a `bootstrap_servers` value reads
   `KAFKA_BOOTSTRAP_SERVERS` from the environment and raises `KeyError` when it is unset.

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

2. **Configure it.** The Kafka configuration reads `KAFKA_*` environment variables; the full list
   is in `apply_environment_overrides` in
   `event_bus/models/config/model_kafka_event_bus_config.py`. There is no bus-wide consumer group
   setting for Kafka; group ids are set per subscription.

3. **Publish.** `await bus.publish(topic, key, value, headers=None)` returns a
   `ModelPublishReceipt` holding the partition and offset the broker assigned. The key decides the
   partition, so messages with the same key keep their order. When `headers` is omitted, the bus
   builds a `ModelEventHeaders` itself. `publish` raises `InfraUnavailableError` if `start()` has
   not been called, and `InfraConnectionError` if every retry fails. Topic names have the form
   `onex.<kind>.<producer>.<event-name>.v<n>` and carry no environment prefix; environments are
   kept apart by running separate brokers. The rules are in
   [Topic naming standard](../reference/onex-topic-taxonomy.md) and the
   [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md).

4. **Subscribe.** The consumer group comes from an explicit `group_id`, or from a
   `ModelNodeIdentity(env, service, node_name, version)` (from `omnibase_infra.models`), from which
   the bus derives `{env}.{service}.{node_name}.{purpose}.{version}`. `subscribe` raises
   `ValueError` when neither is given or `on_message` is missing. The second positional argument is
   the node identity, so pass a group name as `group_id=` by keyword. The naming rule is recorded
   in the [consumer group naming ADR](../reference/omnibase-infra-adr-consumer-group-naming.md).

   ```python
   from omnibase_infra.models import ModelNodeIdentity

   identity = ModelNodeIdentity(env="dev", service="my-service",
                                node_name="event-processor", version="v1")

   async def handler(msg):
       print(msg.topic, msg.value)

   handle = await bus.subscribe("onex.evt.platform.node-heartbeat.v1", identity, handler)
   # or: await bus.subscribe(topic, group_id="my-group", on_message=handler)
   ```

   Each message arrives as a `ModelEventMessage` with `topic`, `key`, `value`, `headers`, `offset`
   and `partition`. Several callbacks may subscribe to one topic; each receives every message. The
   in-memory bus has the same `subscribe` signature, without `auto_offset_reset`.

5. **Handle failures and check health.** After `circuit_breaker_threshold` consecutive broker
   failures (default 5) the circuit opens and calls fail fast until
   `circuit_breaker_reset_timeout` (default 30 s) passes; see
   [the ONEX circuit breaker pattern](onex-circuit-breaker-pattern.md). The bus raises the
   infrastructure error types from `omnibase_infra.errors` (see
   [error handling best practices](../guides/onex-error-handling-best-practices.md)). On the Kafka
   bus, `await bus.health_check()` returns a dictionary whose `healthy` entry is true only when the
   bus is started, the producer is open and the dispatch-deadline status is not `unhealthy`.
   Dead-letter topics are covered in [DLQ message format](dlq-message-format.md) and the
   [DLQ replay runbook](../runbooks/omnibase-infra-dlq-replay.md).

## Where it lives

Repository `omnibase_infra`: `omnibase_infra.event_bus.event_bus_kafka` and
`omnibase_infra.event_bus.event_bus_inmemory`, with the Kafka configuration model in
`event_bus/models/config/model_kafka_event_bus_config.py`.

## Current limits

- In `omnibase_infra`, the in-memory bus does not cross process boundaries; Kafka is required
  infrastructure for a multi-process deployment
  ([ADR](../reference/omnibase-infra-adr-kafka-required-infrastructure.md)).
- In `omnibase_infra`, a publish receipt says the broker accepted the record and is not by itself
  a claim that the record is durable; a caller that needs that claim passes the receipt to a
  confirmation strategy in `omnibase_infra.event_bus.confirmation`, which reads the record back.
- In `omnibase_infra`, `EventBusKafka` is not in the exports of `omnibase_infra.event_bus`; import
  it from its module as above.

## Related

- [Canonical publish interface ADR](../reference/omnibase-infra-adr-canonical-publish-interface-policy.md)
- [Message dispatch engine](message-dispatch-engine.md)
- [Correlation id tracking](omnibase-infra-correlation-id-tracking.md)
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md)
- [Async and thread safety](omnibase-infra-async-thread-safety.md)
- [Topic catalog architecture](topic-catalog-architecture.md)
