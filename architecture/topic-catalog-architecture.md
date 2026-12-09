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
nodes publish to and subscribe to each one. A dashboard or any other client sends a query on the
bus and gets back a snapshot listing the active topics with their publisher and subscriber counts.

The catalog does not create topics or decide where messages go. Topics are created from node
contracts at runtime start (see [Event streaming topics](event-streaming-topics.md)); the catalog
reports what has been declared.

All the code is in `omnibase_infra`, mostly under the registration orchestrator node
(`src/omnibase_infra/nodes/node_registration_orchestrator/`).

## The request path

1. A client publishes a `ModelTopicCatalogQuery` on `onex.cmd.platform.topic-catalog-query.v1`.
2. The registration orchestrator subscribes to that topic (it is in the `event_bus` section of its
   contract). `DispatcherTopicCatalogQuery` receives the message and passes it to
   `HandlerTopicCatalogQuery`.
3. The handler calls `build_catalog()` on whichever catalog service the runtime registered (next
   section).
4. The handler returns exactly one event, a `ModelTopicCatalogResponse`, which is published on
   `onex.evt.platform.topic-catalog-response.v1`. The response carries the correlation id of the
   incoming request (a new one is generated when the request has none), which is how a client
   matches a response to its query.

The handler never raises to its caller. Problems come back in the response's `warnings` field.

A third topic, `onex.evt.platform.topic-catalog-changed.v1`, with the model
`ModelTopicCatalogChanged`, is declared in the orchestrator's contract. No code outside the model
package constructs that event, so clients should not wait for it.

## Two catalog services

`HandlerTopicCatalogQuery` depends only on `ProtocolTopicCatalogService`
(`omnibase_infra.services.protocol_topic_catalog_service`), a protocol with one method:

```python
async def build_catalog(
    self,
    correlation_id: UUID,
    include_inactive: bool = False,
    topic_pattern: str | None = None,
) -> ModelTopicCatalogResponse
```

Two classes implement it. When the orchestrator is wired
(`nodes/node_registration_orchestrator/wiring.py`), it asks the container for
`HandlerTopicCatalogPostgres` first and falls back to `ServiceTopicCatalog`. If neither is
registered, that wiring does not register `HandlerTopicCatalogQuery`. The orchestrator contract
also marks the handler `zero_arg_constructible`, so the runtime's contract-driven wiring can build
it with no catalog service, and it then answers every query with an empty catalog and the warning
`internal_error`. Which of the two services a given deployment uses depends on what its container
registers.

### `HandlerTopicCatalogPostgres` (database)

`omnibase_infra.handlers.handler_topic_catalog_postgres.HandlerTopicCatalogPostgres(container,
pool=None, topic_resolver=None, query_timeout_seconds=5.0)` reads the `subscribe_topics` and
`publish_topics` JSONB columns of the `node_registrations` table, which holds one row per
registered node.

- **Version.** The catalog version is computed from `md5(MAX(updated_at)::text)` over that table,
  taking the last eight hex digits as an integer. It changes when the newest `updated_at` changes.
- **Cache.** Responses are cached in the process by version. Each call reads the version; while it
  is unchanged, the cached response is returned without reading the rows again.
- **Failures.** Each query has a `query_timeout_seconds` budget. With no connection pool, a
  timeout or a database error, the handler returns an empty catalog with the warning
  `db_unavailable`.
- **Lifecycle.** The container calls `initialize()` and `shutdown()`.

### `ServiceTopicCatalog` (contract files)

`omnibase_infra.services.service_topic_catalog.ServiceTopicCatalog(container, topic_resolver=None,
contracts_dir=None)` builds the catalog from files instead of the database:

- It reads every `contract.yaml` under `contracts_dir` (by default the `nodes/` directory of the
  installed `omnibase_infra` package) and takes `event_bus.publish_topics` and
  `event_bus.subscribe_topics` from each. The publisher or subscriber name is the contract's
  `name` field.
- It builds the catalog once, on the first call, and keeps it for the life of the instance. Later
  calls only apply the caller's filters.
- The version is the number of contract files it parsed. A missing directory gives an empty
  catalog with version 0.
- Every entry has an empty `description`, `partitions=1` and no tags, because contracts do not
  supply those values here.
- `increment_version()` always returns -1.

## The models

The models are in `omnibase_infra.models.catalog`.

**`ModelTopicCatalogQuery`**: `correlation_id` (required), `client_id` (required, 1-256
characters), `include_inactive` (default `False`), `topic_pattern` (optional fnmatch glob such as
`onex.evt.platform.*`, limited to the characters `a-z A-Z 0-9 . * ? _ -`), `schema_version`.

**`ModelTopicCatalogResponse`**: `correlation_id`, `topics` (sorted by suffix), `catalog_version`
(0 or more), `node_count`, `generated_at`, `warnings`, `schema_version`.

**`ModelTopicCatalogEntry`**: `topic_suffix`, `topic_name`, `description`, `partitions`,
`publisher_count`, `subscriber_count`, `tags`, and `is_active`, which is always computed as true
when the topic has at least one publisher or subscriber. Inactive topics are left out unless the
query sets `include_inactive`.

`topic_name` is the suffix passed through `TopicResolver`. Topic names carry no environment
prefix, so it normally equals `topic_suffix`.

## Warnings

A response with an empty `warnings` tuple is a complete answer. The values a client can receive:

| Warning | Produced by | Meaning |
|---------|-------------|---------|
| `invalid_query_payload` | query handler | The query could not be read; the response is empty |
| `internal_error` | query handler | An unexpected error, or no catalog service configured; the response is empty |
| `db_unavailable` | PostgreSQL handler | No pool, a timeout or a database error; the response is empty |
| `parse_error:<directory>` | contract service | A `contract.yaml` in that directory could not be parsed and was skipped |
| `unresolvable_topic:<suffix>` | both services | The resolver rejected that suffix; the entry uses the raw suffix as its name |

`omnibase_infra.models.catalog.catalog_warning_codes` also defines `consul_unavailable`,
`consul_scan_timeout`, `consul_kv_max_keys_reached`, `partial_node_data` and `version_unknown`.
Neither catalog service produces them.

## Resilience

`DispatcherTopicCatalogQuery` wraps the handler in a circuit breaker for the Kafka transport:
three consecutive failures open it, and it tries again after 20 seconds. While it is open the
dispatcher raises `InfraUnavailableError` instead of calling the handler. See
[the ONEX circuit breaker pattern](onex-circuit-breaker-pattern.md).

## Limits

- The catalog reports declarations, not live traffic. A topic counts as active because a node
  declares it, whether or not messages flow on it.
- The PostgreSQL service only knows about nodes that have registered; the contract service only
  knows about contracts in the directory it scans.
- There is no change notification today; a client that needs a fresh view sends a new query.

## Related

- [Registration workflow](registration-workflow.md)
- [Node registration orchestrator](../reference/omnibase-infra-node-registration-orchestrator.md)
- [Event streaming topics](event-streaming-topics.md)
- [omnibase_infra topic taxonomy](../reference/omnibase-infra-topic-taxonomy.md)
