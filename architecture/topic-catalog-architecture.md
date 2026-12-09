---
type: architecture
status: accepted
date: "2026-07-21"
title: "Topic Catalog Architecture"
topics: [omnibase-infra, topic, catalog]
refs: []
---

# Topic Catalog Architecture

## What the topic catalog is

The topic catalog answers one question for a running platform: which topics exist, and which
nodes publish to and subscribe to each one. A client sends a query on the bus and gets a snapshot
back.

The catalog does not create topics or decide where messages go. Topics are created from node
contracts at runtime start (see [Event streaming topics](event-streaming-topics.md)); the catalog
reports what has been declared.

## How it works

1. A client publishes a `ModelTopicCatalogQuery` on `onex.cmd.platform.topic-catalog-query.v1`.
2. The registration orchestrator subscribes to that topic. `DispatcherTopicCatalogQuery` receives
   the message and passes it to `HandlerTopicCatalogQuery`.
3. The handler calls `build_catalog()` on a catalog service, through the protocol
   `ProtocolTopicCatalogService`. Two classes implement it: `HandlerTopicCatalogPostgres` reads the
   `subscribe_topics` and `publish_topics` columns of the `node_registrations` table, which holds
   one row per registered node, and `ServiceTopicCatalog` reads every `contract.yaml` under its
   `contracts_dir` (by default the `nodes/` directory of the installed `omnibase_infra` package).
   When the orchestrator is wired, it asks the container for `HandlerTopicCatalogPostgres` first
   and falls back to `ServiceTopicCatalog`.
4. The handler returns exactly one event, a `ModelTopicCatalogResponse`, which is published on
   `onex.evt.platform.topic-catalog-response.v1`. The response carries the correlation id of the
   incoming request (a new one is generated when the request has none), which is how a client
   matches a response to its query.

The handler never raises to its caller. Problems come back in the response's `warnings` field.

## Where it lives

All the code is in `omnibase_infra`, mostly under the registration orchestrator node
(`src/omnibase_infra/nodes/node_registration_orchestrator/`). The protocol is in
`omnibase_infra.services.protocol_topic_catalog_service`, the database service in
`omnibase_infra.handlers.handler_topic_catalog_postgres` and the contract-file service in
`omnibase_infra.services.service_topic_catalog`.

## Current limits

- In `omnibase_infra`, the catalog reports declarations, not live traffic.
- In `omnibase_infra`, the PostgreSQL service only knows about nodes that have registered; the
  contract service only knows about contracts in the directory it scans, and it builds its catalog
  once, on the first call, and keeps it for the life of the instance.
- In `omnibase_infra`, there is no change notification today: the topic
  `onex.evt.platform.topic-catalog-changed.v1` is declared in the orchestrator's contract, but no
  code outside the model package constructs its event, so a client that needs a fresh view sends
  a new query.
- In `omnibase_infra`, `DispatcherTopicCatalogQuery` wraps the handler in a circuit breaker for the
  Kafka transport: three consecutive failures open it, it tries again after 20 seconds, and while
  it is open the dispatcher raises `InfraUnavailableError` instead of calling the handler (see
  [the ONEX circuit breaker pattern](onex-circuit-breaker-pattern.md)).

## Related

- [Registration workflow](registration-workflow.md)
- [Node registration orchestrator](../reference/omnibase-infra-node-registration-orchestrator.md)
- [Event streaming topics](event-streaming-topics.md)
- [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md)
