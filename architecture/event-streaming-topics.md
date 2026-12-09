---
type: architecture
status: accepted
date: "2026-07-21"
title: "ONEX Event Streaming Topics - Specification (v1)"
topics: [omnibase-infra, event, streaming, topics]
refs: []
---

# ONEX Event Streaming Topics

This page explains how a topic comes to exist on an ONEX broker: where its name is declared, how
the runtime creates it, how code refers to it, and which topics the platform itself uses for node
registration. The naming rules themselves are on the
[topic naming standard](../reference/onex-topic-taxonomy.md) page, and the full list of platform
topics is in the [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md).

## Topic names in one paragraph

Every topic is named `onex.<kind>.<producer>.<event-name>.v<n>`, for example
`onex.evt.platform.node-registration.v1`. `kind` is `evt`, `cmd`, `intent`, `snapshot` or `dlq`;
`producer` is the repository or domain that owns the topic; the event name is kebab-case. Names
carry no environment prefix. Environments use separate brokers, and by default `TopicResolver`
(`omnibase_infra.topics.topic_resolver`) returns a validated name unchanged.

## 1. Declared in the node contract

A node lists the topics it consumes and produces in the `event_bus` section of its
`contract.yaml`. This excerpt is from the registration orchestrator in `omnibase_infra`
(`src/omnibase_infra/nodes/node_registration_orchestrator/contract.yaml`):

```yaml
event_bus:
  subscribe_topics:
    - "onex.evt.platform.node-introspection.v1"
    - "onex.intent.platform.runtime-tick.v1"
    - "onex.cmd.platform.node-registration-acked.v1"
    - "onex.evt.platform.node-heartbeat.v1"
    - "onex.cmd.platform.topic-catalog-query.v1"
    - "onex.cmd.platform.request-introspection.v1"
  publish_topics:
    - "onex.evt.platform.node-registration-result.v1"
    - "onex.evt.platform.node-registration-initiated.v1"
    # ...
```

The runtime reads these lists to wire subscriptions, so node code takes its topics from the
contract and does not need to spell them; see
[Repository map and runtime concepts](repository-map-and-runtime-concepts.md).

A contract may also give a published topic its own broker settings in a `published_events` entry:

```yaml
published_events:
  - topic: "onex.evt.platform.topic-catalog-response.v1"
    event_type: "TopicCatalogResponse"
    topic_config:
      partitions: 1
      replication_factor: 2
      kafka_config:
        "retention.ms": "3600000"
        "cleanup.policy": "delete"
```

## 2. Created by the runtime at start

When the runtime uses Kafka, `TopicProvisioner` (`omnibase_infra.event_bus.service_topic_manager`)
makes sure the topics exist before the runtime attaches its consumers:

1. It scans the contracts it is given, through `ContractTopicExtractor`, and builds one
   `ModelTopicSpec` per topic. When `ONEX_RUNTIME_NODE_SELECTION` is set, only topics declared by
   the selected contracts are kept.
2. A topic whose contract gives no partition count gets `DEFAULT_EVENT_TOPIC_PARTITIONS`, which
   is 6 (`omnibase_infra.topics.model_topic_spec`); a lane can lower that with
   `ONEX_TOPIC_PROVISIONER_MAX_PARTITIONS`. An undeclared replication factor is resolved by the
   environment's replication policy when the topic is created.
3. It lists the broker's existing topics and creates only the missing ones.

Creation is best effort: a failure to create one topic, or a broker that cannot be reached, is
logged as a warning and does not stop startup. Partition or replication differences on topics
that already exist are reported as drift and never changed. A topic spec that breaks the
environment's replication policy is the exception: the pass raises `TopicReplicationPolicyError`
and creates nothing.

`omnibase_infra.topics.platform_topic_suffixes` also holds a Python tuple of topic specs,
`ALL_PROVISIONED_TOPIC_SPECS`. Its own comments mark it as transitional; the provisioner does not
read it, and new per-topic settings belong in the owning contract.

## 3. Referred to from code through generated enums

Code that has to name a topic, such as tests and tools, uses generated enums rather than string
literals. `scripts/generate_topic_enums.py` in `omnibase_infra` reads the `contract.yaml` files
under `src/omnibase_infra/nodes/` and writes one enum per producer to
`src/omnibase_infra/enums/generated/`, for example `EnumPlatformTopic` in `enum_platform_topic.py`
and `EnumOmniclaudeTopic` in `enum_omniclaude_topic.py`. It also reads a few `topics.yaml`
manifests. Each member's value is read from its contract at import time, so the enum cannot
disagree with the contract.

`omnibase_infra.topics` also exports `SUFFIX_*` constants for platform topics, for example
`SUFFIX_NODE_REGISTRATION`. Its docstring says domain services should not import them; they
should take topic names from their own contracts.

## Platform topics for node registration

These are the main topics the registration orchestrator declares (the contract excerpt above,
plus part of its publish list; the contract declares more):

| Topic | Direction for the orchestrator |
|-------|-------------------------------|
| `onex.evt.platform.node-introspection.v1` | consumes: a node announces itself |
| `onex.evt.platform.node-heartbeat.v1` | consumes and publishes |
| `onex.cmd.platform.request-introspection.v1` | consumes: ask nodes to announce themselves |
| `onex.cmd.platform.node-registration-acked.v1` | consumes |
| `onex.intent.platform.runtime-tick.v1` | consumes: the clock for timeouts |
| `onex.evt.platform.node-registration.v1` | publishes |
| `onex.evt.platform.node-registration-initiated.v1`, `-accepted`, `-rejected`, `-result`, `-ack-received`, `-ack-timed-out` (each `.v1`) | publishes |
| `onex.evt.platform.node-became-active.v1` | publishes |
| `onex.evt.platform.node-liveness-expired.v1` | publishes |
| `onex.cmd.platform.topic-catalog-query.v1` | consumes |
| `onex.evt.platform.topic-catalog-response.v1`, `onex.evt.platform.topic-catalog-changed.v1` | publishes |

How the registration flow uses them is described in
[Registration workflow](registration-workflow.md); the topic catalog topics are covered in
[Topic catalog architecture](topic-catalog-architecture.md).

## Dead-letter topics

By default, messages that fail processing go to dead-letter topics named
`onex.dlq.omnibase-infra.<category>.v1`, for example `onex.dlq.omnibase-infra.events.v1`
(`omnibase_infra.event_bus.topic_constants`); `KAFKA_DEAD_LETTER_TOPIC` can set one fixed topic
instead. See [DLQ message format](dlq-message-format.md) and
[Event bus integration](event-bus-integration.md).

## Checks

`omnibase_infra` checks topic names in contracts and Python sources with
`scripts/validation/lint_topic_names.py`, and keeps further topic checks beside it under
`scripts/` (for example `check_contract_topic_parity.py` and `check_topic_drift.py`). The core
validator is `omnibase_core.validation.validate_topic_suffix`.

## Limits

- Topic creation at startup is best effort, so a runtime can start while some topics are missing.
  `TopicProvisioner.confirm_topics_ready` polls broker metadata until the named topics have the
  expected partitions, leaders and replication, and gives a reason for each topic that is not
  ready.
- Per-topic settings for topics owned by other repositories are still partly held in the
  transitional tuple rather than in their contracts.
- Retention and partition counts vary per topic. Read the owning contract's `topic_config`
  before relying on a value.

## Related

- [Topic naming standard](../reference/onex-topic-taxonomy.md)
- [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md)
- [Correlation id tracking](omnibase-infra-correlation-id-tracking.md)
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md)
- [Error handling best practices](../guides/onex-error-handling-best-practices.md)
