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

`EnumMessageCategory` is defined in `omnibase_core.enums.enum_execution_shape` and re-exported as
`omnibase_infra.enums.EnumMessageCategory`. Its members are `EVENT` (`"event"`), something that
happened, a past-tense immutable fact; `COMMAND` (`"command"`), a request to do something; and
`INTENT` (`"intent"`).

## How it works

1. **The topic name gives the category.** The kind `evt` gives `EVENT`, `cmd` gives `COMMAND`
   and `intent` gives `INTENT`. `EnumMessageCategory.from_topic(topic)` does the lookup.

   ```python
   from omnibase_infra.enums import EnumMessageCategory

   EnumMessageCategory.from_topic("onex.evt.platform.node-introspection.v1")  # EVENT
   EnumMessageCategory.from_topic("onex.cmd.platform.request-introspection.v1")  # COMMAND
   EnumMessageCategory.from_topic("invalid.topic")  # None
   ```

2. **Dispatch uses it.** When a message arrives, `MessageDispatchEngine`
   (`omnibase_infra.runtime.message_dispatch_engine`) first calls `EnumMessageCategory.from_topic`
   on the topic it arrived on. If that returns `None`, the dispatch ends with status
   `INVALID_MESSAGE`. Otherwise the engine looks for dispatchers registered for that category and
   the message type. See [Message dispatch engine](message-dispatch-engine.md).

So to change what kind of message a node receives, change the topic it subscribes to in its
contract.

`EnumExecutionShape`, in the same core module, lists the routes the architecture allows: events to
orchestrators or reducers, intents to effects, and commands to orchestrators or effects.
`EnumExecutionShape.get_source_category(shape)` and `get_target_node_kind(shape)` read a shape's
category and target node kind. The four node kinds are described in
[Repository map and runtime concepts](repository-map-and-runtime-concepts.md).

## Where it lives

The enums are in `omnibase_core`, in `omnibase_core.enums.enum_execution_shape`. The code that
applies them is in `omnibase_infra`, in `omnibase_infra.runtime.message_dispatch_engine` and
`omnibase_infra.runtime.auto_wiring.handler_wiring`.

## Current limits

- In `omnibase_core`, `omnibase_core.models.events` still exports `ModelTopicNaming`, which builds
  names of the form `<environment>.<domain>.<category>s.<version>`, for example
  `dev.user-service.events.v1`; these names do not follow the current topic format, which has no
  environment prefix, and no source in `omnibase_infra`, `omnimarket` or `omniclaude` uses the
  class.

## Related

- [Topic naming standard](../reference/onex-topic-taxonomy.md)
- [Event streaming topics](event-streaming-topics.md)
- [Message dispatch engine](message-dispatch-engine.md)
- [Event bus integration](event-bus-integration.md)
