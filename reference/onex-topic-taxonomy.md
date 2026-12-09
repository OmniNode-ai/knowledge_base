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
code that checks it, and where topic names are declared.

## The format

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

For example `onex.evt.platform.node-heartbeat.v1` or `onex.cmd.platform.topic-catalog-query.v1`.

The rules, as enforced by `validate_topic_suffix` in `omnibase_core.validation.validator_topic_suffix`:

1. The whole name is lowercase.
2. It starts with `onex.`.
3. It has exactly five dot-separated segments.
4. The second segment, the kind, is one of `cmd`, `evt`, `intent`, `snapshot` or `dlq`.
5. The producer and event-name segments are kebab-case: lowercase letters, digits and single
   hyphens, starting with a letter and not ending with a hyphen.
6. The name does not start with an environment prefix (`dev`, `staging`, `prod`, `test` or
   `local`).
7. It contains no control characters.

The producer segment names the repository or domain that owns the topic, such as `platform`,
`omnibase-infra`, `omniclaude` or `omnimarket`. Topic names are the same in every environment.
Environments are separated by running separate brokers, not by prefixing names. How the kind maps
to a message category is on [Message category to topic mapping](../architecture/onex-message-topic-mapping.md).

## How it works

1. **Declare the name.** A node declares the topics it publishes and subscribes to in its
   `contract.yaml`, and the runtime resolves those topics and wires the bus; see
   [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md).
   Names that several repositories share are in `omnibase_core.topics.TopicBase`, a string enum
   loaded from `topic_base_names.yaml` beside it; `build_topic(base)` validates one and returns it
   unchanged. `omnibase_core/contracts/topic_registry.yaml` records registered topics with an
   owner, a `schema_ref` naming the payload model, and a durability tier (`durable`, `transient`
   or `ephemeral`).

2. **Check the name.**

   ```python
   from omnibase_core.validation import parse_topic_suffix, validate_topic_suffix

   result = validate_topic_suffix("onex.evt.omnimemory.intent-stored.v1")
   result.is_valid            # True
   result.parsed.kind         # 'evt'
   result.parsed.producer     # 'omnimemory'

   validate_topic_suffix("dev.onex.evt.omnimemory.intent-stored.v1").is_valid  # False
   ```

   `parse_topic_suffix` returns the parts directly, and `is_valid_topic_suffix` returns a plain
   boolean. These two and `validate_topic_suffix` are stateless and safe to call from any thread. `omnibase_infra` has its own
   linter, `scripts/validation/lint_topic_names.py`, which checks topic strings in `contract.yaml`
   files and Python sources against the same format.

3. **Find the platform's topics.** The platform's own topics are listed in the
   [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md), and how they are provisioned
   is described in [Event streaming topics](../architecture/event-streaming-topics.md).

## Where it lives

Repository `omnibase_core`: the validator in `omnibase_core.validation.validator_topic_suffix`
(`validate_topic_suffix` and `parse_topic_suffix` are exported from `omnibase_core.validation`). Repository `omnibase_infra`: the
linter in `scripts/validation/lint_topic_names.py`.

## Current limits

- In `omnibase_core`, `compose_full_topic(env_prefix, suffix)`, which builds `dev.onex...` style
  names, still exists in the validator module but emits a `DeprecationWarning` and should not be
  used for new code.
- In `omnibase_core`, the older module `omnibase_core.constants.constants_topic_taxonomy` builds
  three-part names of the form `onex.<domain>.<type>` (for example
  `topic_name("registration", "events")` gives `'onex.registration.events'`); these names do not
  pass `validate_topic_suffix` and are not the names node contracts declare.
- In `omnibase_core`, three platform baseline topics, `onex.evt.platform.contract-registered.v1`,
  `onex.evt.platform.contract-deregistered.v1` and `onex.evt.platform.node-heartbeat.v1`
  (`PLATFORM_BASELINE_TOPIC_SUFFIXES` in that module), are wired at runtime start rather than
  through contracts.

## Related

- [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md): the platform topic list
- [Message category to topic mapping](../architecture/onex-message-topic-mapping.md)
- [Topic catalog architecture](../architecture/topic-catalog-architecture.md)
