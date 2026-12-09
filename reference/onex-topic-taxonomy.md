---
type: reference
status: current
date: "2025-12-19"
title: "ONEX Kafka Topic Naming Standard"
topics: [onex, kafka, topic-naming, event-bus]
refs: []
---

# ONEX Kafka Topic Naming Standard

Every topic on the ONEX event bus has a name of the same shape. This page states that shape, the
code that checks it, and where real topic names are declared. It also describes an older
three-part naming module that is also in `omnibase_core`, so a reader who meets it knows what it
is.

## The format

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

For example `onex.evt.platform.node-heartbeat.v1` or `onex.cmd.platform.topic-catalog-query.v1`.

The rules, as enforced by `validate_topic_suffix` in `omnibase_core.validation.validator_topic_suffix`:

1. The whole name is lowercase. Nothing is normalised; an uppercase name is rejected.
2. It starts with `onex.`.
3. It has exactly five dot-separated segments.
4. The second segment, the kind, is one of `cmd`, `evt`, `intent`, `snapshot` or `dlq`.
5. The producer and event-name segments are kebab-case: lowercase letters, digits and single
   hyphens, starting with a letter and not ending with a hyphen.
6. The last segment is `v` followed by an integer.
7. The name does not start with an environment prefix (`dev`, `staging`, `prod`, `test` or
   `local`).
8. It contains no control characters.

The constants behind these rules (`TOPIC_PREFIX`, `ENV_PREFIXES`, `VALID_TOPIC_KINDS`,
`TOPIC_SUFFIX_PATTERN`, `KEBAB_CASE_PATTERN`, `VERSION_PATTERN`, `EXPECTED_SEGMENT_COUNT`) live in
`omnibase_core.utils.util_topic_suffix`.

### Kinds

| Kind | Meaning |
|------|---------|
| `evt` | An event: something that happened, an immutable fact |
| `cmd` | A command: a request for something to be done |
| `intent` | An intent: a request for an outcome, usually carried out by an effect node |
| `snapshot` | A state snapshot, typically on a compacted topic |
| `dlq` | A dead-letter topic holding messages that failed processing |

The producer segment names the repository or domain that owns the topic, such as `platform`,
`omnibase-infra`, `omniclaude` or `omnimarket`.

### No environment in the name

Topic names are the same in every environment. Environments are separated by running separate
brokers, not by prefixing names. `compose_full_topic(env_prefix, suffix)`, which builds
`dev.onex...` style names, still exists in the validator module but emits a
`DeprecationWarning` and should not be used for new code.

## Checking a name

```python
from omnibase_core.validation import parse_topic_suffix, validate_topic_suffix

result = validate_topic_suffix("onex.evt.omnimemory.intent-stored.v1")
result.is_valid            # True
result.parsed.kind         # 'evt'
result.parsed.producer     # 'omnimemory'

validate_topic_suffix("dev.onex.evt.omnimemory.intent-stored.v1").is_valid  # False
```

`validate_topic_suffix` returns a `ModelTopicValidationResult`. Its `parsed` field is a
`ModelTopicSuffixParts` with `kind`, `producer`, `event_name`, `version` (an integer) and
`raw_suffix`. `parse_topic_suffix` returns the parts directly, and `is_valid_topic_suffix`
returns a plain boolean. All three are stateless and safe to call from any thread.

`omnibase_infra` has its own linter, `scripts/validation/lint_topic_names.py`, which checks topic
strings in `contract.yaml` files and Python sources against the same format (it also accepts a
dotted name after `onex.snapshot.<producer>.`).

## Where topic names come from

A topic name is declared once and read everywhere else.

- **Node contracts.** A node lists the topics it uses in the `event_bus` section of its
  `contract.yaml`, under `subscribe_topics` and `publish_topics`. The runtime reads these and wires
  the bus. Node code does not spell topic names; see
  [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md).
- **Shared wire names.** `omnibase_core.topics.TopicBase` is a string enum of topic names that
  several repositories share, loaded from `topic_base_names.yaml` beside it. `build_topic(base)`
  validates one and returns it unchanged.
- **Core topic registry.** `omnibase_core/contracts/topic_registry.yaml` records registered topics
  with an owner, a `schema_ref` naming the payload model, and a durability tier (`durable`,
  `transient` or `ephemeral`).
- **Platform topics.** The platform's own topics (node registration, heartbeat, topic catalog,
  dead-letter and others) are listed in the
  [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md), and how they are provisioned
  is described in [Event streaming topics](../architecture/event-streaming-topics.md).

## The three-part taxonomy module

`omnibase_core.constants.constants_topic_taxonomy` uses a different, three-part form. Its
`topic_name(domain, topic_type)` builds three-part names of the form `onex.<domain>.<type>`, where
`<type>` is `commands`, `events`, `intents`, `snapshots` or `dlq`:

```python
topic_name("registration", "events")   # 'onex.registration.events'
```

The module defines such names for four domains (`TOPIC_REGISTRATION_*`, `TOPIC_DISCOVERY_*`,
`TOPIC_RUNTIME_*`, `TOPIC_METRICS_*`). These names do not pass `validate_topic_suffix` and are not
the names node contracts declare. The parts of the module still in use are:

- the mapping between the short kind tokens and `EnumTopicType` values
  (`get_token_to_topic_type()`, `get_topic_type_to_token()`), for example `evt` to
  `EnumTopicType.EVENTS`;
- three platform baseline topics already in the five-segment form, wired at runtime start rather
  than through contracts: `onex.evt.platform.contract-registered.v1`,
  `onex.evt.platform.contract-deregistered.v1` and `onex.evt.platform.node-heartbeat.v1`
  (`PLATFORM_BASELINE_TOPIC_SUFFIXES`);
- retention and cleanup defaults per type:

| Type | `retention.ms` | Cleanup policy |
|------|----------------|----------------|
| commands | 604800000 (7 days) | `delete` |
| events | 2592000000 (30 days) | `delete` |
| intents | 86400000 (1 day) | `delete` |
| snapshots | 604800000 (7 days) | `compact,delete` |
| audit | 2592000000 (30 days) | |

These are defaults defined in core. The partition count and retention of a provisioned topic come
from the topic's own specification in `omnibase_infra`, described in
[Event streaming topics](../architecture/event-streaming-topics.md).

## Related

- [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md): the platform topic list
- [Message category to topic mapping](../architecture/onex-message-topic-mapping.md): how the kind
  segment decides routing
- [Topic catalog architecture](../architecture/topic-catalog-architecture.md)
