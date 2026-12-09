---
type: architecture
status: accepted
date: "2026-09-02"
title: "Message Category to Topic Mapping"
topics:
  - omnibase-core
  - message
  - topic
  - mapping
refs: []
---

# Message Category to Topic Mapping

Every message on the ONEX event bus belongs to one of three categories: an event, a command or an
intent. The category is not a field the sender fills in. It is read from the topic name, and the
dispatch engine uses it to pick the dispatchers that may receive the message. This page explains
that mapping and the code that applies it.

## The three categories

`EnumMessageCategory` is defined in `omnibase_core.enums.enum_execution_shape` and re-exported as
`omnibase_infra.enums.EnumMessageCategory`.

| Member | Value | Meaning |
|--------|-------|---------|
| `EVENT` | `"event"` | Something that happened: a past-tense, immutable fact |
| `COMMAND` | `"command"` | A request to do something |
| `INTENT` | `"intent"` | A desire to achieve an outcome; routed to an effect node |

## From topic to category

Topic names have the form `onex.<kind>.<producer>.<event-name>.v<n>` (see the
[topic naming standard](../reference/onex-topic-taxonomy.md)). The kind segment gives the
category:

| Kind segment | Category |
|--------------|----------|
| `evt` | `EVENT` |
| `cmd` | `COMMAND` |
| `intent` | `INTENT` |
| `snapshot`, `dlq` | none by themselves (see below) |

`EnumMessageCategory.from_topic(topic)` does the lookup. It lowercases the name, splits it on dots
and returns a category when one of the segments is `evt`, `cmd` or `intent`, or one of the plural
forms `events`, `commands`, `intents`. A name with none of those segments returns `None`.
The match is on whole segments, so `eventsource` does not count as `events`. The match looks at
every segment, not only the kind, so a dead-letter name such as
`onex.dlq.omnibase-infra.events.v1` still returns `EVENT` through its `events` segment, while
`onex.snapshot.projection.cost.summary.v1` returns `None`.

```python
from omnibase_infra.enums import EnumMessageCategory

EnumMessageCategory.from_topic("onex.evt.platform.node-introspection.v1")  # EVENT
EnumMessageCategory.from_topic("onex.cmd.platform.request-introspection.v1")  # COMMAND
EnumMessageCategory.from_topic("invalid.topic")  # None
```

Related helpers on the enum: `from_suffix("evt")` maps a single segment; `try_from_topic(topic)`
returns `(category, None)` or `(None, error_message)`; `is_event()`, `is_command()` and
`is_intent()` test a member; and `topic_suffix` gives the plural form (`"events"`, `"commands"`,
`"intents"`).

## Which node kinds receive which category

`EnumExecutionShape`, in the same module, lists the routes the architecture allows:

| Shape | Category | Target node kind |
|-------|----------|------------------|
| `EVENT_TO_ORCHESTRATOR` | `EVENT` | orchestrator |
| `EVENT_TO_REDUCER` | `EVENT` | reducer |
| `INTENT_TO_EFFECT` | `INTENT` | effect |
| `COMMAND_TO_ORCHESTRATOR` | `COMMAND` | orchestrator |
| `COMMAND_TO_EFFECT` | `COMMAND` | effect |

`EnumExecutionShape.get_source_category(shape)` and `get_target_node_kind(shape)` read the two
columns. The four node kinds are described in
[Repository map and runtime concepts](repository-map-and-runtime-concepts.md).

## How the runtime applies it

**Dispatch.** When a message arrives, `MessageDispatchEngine`
(`omnibase_infra.runtime.message_dispatch_engine`) first calls
`EnumMessageCategory.from_topic` on the topic it arrived on. If that returns `None`, the dispatch
ends with status `INVALID_MESSAGE`. Otherwise the engine looks for dispatchers registered for that
category and the message type. See [Message dispatch engine](message-dispatch-engine.md).

**Wiring.** When the runtime builds routes from a node's contract
(`omnibase_infra.runtime.auto_wiring.handler_wiring`), each route's category is derived from its
own topic's name with the same `from_topic` call. A handler routing entry may declare
`message_category` only for a topic whose name gives no category; a declaration that contradicts
a derivable category is refused, and a topic with neither a derivable nor a declared category is
refused too. In `omnibase_infra`, the `contract-topic-category` pre-commit hook and CI check
(`omnibase_infra.validators.contract_topic_category`) refuses those two contract shapes at
authoring time, and also a handler entry whose topics span more than one category.

So to change what kind of message a node receives, change the topic it subscribes to in its
contract. There is no separate category setting that can disagree with the topic.

## The environment-prefixed naming helper

`omnibase_core.models.events` still exports `ModelTopicNaming`, which builds names of the form
`<environment>.<domain>.<category>s.<version>`, for example `dev.user-service.events.v1`. Its
factories `for_events`, `for_commands` and `for_intents` take `domain` and a required
`environment`. These names do not follow the current topic format, which has no environment
prefix, and no source in `omnibase_infra`, `omnimarket` or `omniclaude` uses the class. Do not use
it for new topics.

The functions beside it in `omnibase_core.models.events.model_topic_naming`,
`get_topic_category(topic)`, `validate_topic_matches_category(topic, expected_category)` and
`validate_message_topic_alignment(topic, message_category, message_type_name=None)`, all rely on
`EnumMessageCategory.from_topic`, so they work on current topic names as well. The first two are
also exported from `omnibase_core.models.events`; the last raises `ModelOnexError` on a
mismatch.

## Related

- [Topic naming standard](../reference/onex-topic-taxonomy.md)
- [Event streaming topics](event-streaming-topics.md)
- [Message dispatch engine](message-dispatch-engine.md)
- [Event bus integration](event-bus-integration.md)
