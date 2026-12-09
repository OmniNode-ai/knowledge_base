---
type: architecture
status: accepted
date: "2026-07-21"
title: "ONEX Event Streaming Topics - Specification (v1)"
topics: [omnibase-infra, event, streaming, topics]
refs: []
---

# ONEX Event Streaming Topics

This page explains how a topic comes to exist on an ONEX broker: where it is declared, how it is
created, and how code refers to it. The naming rules are on the
[topic naming standard](../reference/onex-topic-taxonomy.md) page, and the platform topics are
listed in the [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md).

Every topic is named `onex.<kind>.<producer>.<event-name>.v<n>`, for example
`onex.evt.platform.node-registration.v1`. `kind` is `evt`, `cmd`, `intent`, `snapshot` or `dlq`,
and names carry no environment prefix.

## How it works

1. **Declared in the node contract.** A node lists the topics it consumes and produces in the
   `event_bus` section of its `contract.yaml`, and the runtime resolves those topics and wires the
   bus (see [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)). This
   excerpt is from the registration orchestrator in `omnibase_infra`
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

   A contract may also give a published topic its own broker settings in a `published_events`
   entry:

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

2. **Created on the broker.** `TopicProvisioner` scans the contracts it is given, through
   `ContractTopicExtractor`, and builds one `ModelTopicSpec` per topic. When
   `ONEX_RUNTIME_NODE_SELECTION` is set, only topics declared by the selected contracts are kept.
   An undeclared replication factor is resolved by the environment's replication policy when the
   topic is created. The provisioner lists the broker's existing topics and creates only the
   missing ones. Creation is best effort: a failure to create one topic, or a broker that cannot be
   reached, is logged as a warning and does not stop startup. A topic spec that breaks the
   environment's replication policy is the exception: the pass raises
   `TopicReplicationPolicyError` and creates nothing.

3. **Referred to from code.** `omnibase_infra` keeps generated topic enums, one per producer, in
   `src/omnibase_infra/enums/generated/`, for example `EnumPlatformTopic` in
   `enum_platform_topic.py`. Each member's value is read from its contract at import time.
   `omnibase_infra.topics` also exports `SUFFIX_*` constants for platform topics, for example
   `SUFFIX_NODE_REGISTRATION`. Its docstring says domain services should not import them; they
   should take topic names from their own contracts.

4. **Checked.** `omnibase_infra` checks topic names with `scripts/validation/lint_topic_names.py`.
   The core validator is `omnibase_core.validation.validate_topic_suffix`.

## Where it lives

Repository `omnibase_infra`: node contracts under `src/omnibase_infra/nodes/` (the registration
orchestrator's is the example above) and the generated enums in
`src/omnibase_infra/enums/generated/`. The name validator is in `omnibase_core.validation`.

## Current limits

- In `omnibase_infra`, topic creation at startup is best effort, so a runtime can start while
  some topics are missing; `TopicProvisioner.confirm_topics_ready` polls broker metadata until the
  named topics have the expected partitions, leaders and replication, and gives a reason for each
  topic that is not ready.
- In `omnibase_infra`, partition or replication differences on topics that already exist are
  reported as drift and never changed.
- In `omnibase_infra`, `ALL_PROVISIONED_TOPIC_SPECS` in
  `omnibase_infra.topics.platform_topic_suffixes` is marked transitional and the provisioner does
  not read it; per-topic settings for topics owned by other repositories are still partly held
  there rather than in their contracts, and new per-topic settings belong in the owning contract.
- In `omnibase_infra`, retention and partition counts vary per topic; read the owning contract's
  `topic_config` before relying on a value.

## Related

- [Topic naming standard](../reference/onex-topic-taxonomy.md)
- [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md)
- [Registration workflow](registration-workflow.md)
- [Topic catalog architecture](topic-catalog-architecture.md)
- [DLQ message format](dlq-message-format.md)
- [Event bus integration](event-bus-integration.md)
- [Correlation id tracking](omnibase-infra-correlation-id-tracking.md)
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md)
- [Error handling best practices](../guides/onex-error-handling-best-practices.md)
