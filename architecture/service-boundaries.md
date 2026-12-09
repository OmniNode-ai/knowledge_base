---
type: architecture
status: accepted
date: "2026-08-25"
title: "Service Ownership & Boundaries"
topics: ["omniclaude", "service-boundaries", "omniintelligence"]
refs: []
---

# Service Ownership & Boundaries

This page describes where `omniclaude` stops and other services begin at runtime: which
services it reaches, how it reaches them, and how each connection is configured. What
belongs in the omniclaude repository as code is covered separately by the
[omniclaude repo charter](omniclaude-repo-charter.md).

## What omniclaude is

omniclaude is the Claude Code plugin layer: lifecycle hooks, agent routing, skills and agent
definitions. It is a Python package (`omninode-claude`) plus plugin files under `plugins/`.
Business logic belongs in omnimarket nodes, not in omniclaude; see the charter.

## How it reaches other services

### Agent routing

Agent routing picks which agent definition should handle a prompt. omniclaude sends a
routing request and waits for the reply on three topics, defined in
`src/omniclaude/hooks/topics.py`:

| Topic | Direction |
|---|---|
| `onex.cmd.omninode.routing-requested.v1` | omniclaude publishes the request |
| `onex.evt.omninode.routing-completed.v1` | omniclaude reads the answer |
| `onex.evt.omninode.routing-failed.v1` | omniclaude reads a failure |

The client is `RoutingEventClient` in `src/omniclaude/lib/core/routing_event_client.py`, a
thin wrapper around `RequestResponseWiring` from `omnibase_infra.runtime`. Its default
request timeout is 5000 ms. Routing over the bus is switched on by `USE_EVENT_ROUTING`,
which defaults to `false`. The routing pipeline itself is described in
[Agent routing architecture](agent-routing-architecture.md).

### omniintelligence

omniintelligence runs its capabilities as ONEX nodes on the event bus. omniclaude uses it
in these ways:

1. **Code analysis**, request and reply over the bus, with topics defined in
   `src/omniclaude/lib/config/intelligence_config.py` and consumed by omniintelligence's
   `node_intelligence_orchestrator`: the request goes on
   `onex.cmd.omniintelligence.code-analysis.v1`, the result comes back on
   `onex.evt.omniintelligence.code-analysis-completed.v1` and a failure on
   `onex.evt.omniintelligence.code-analysis-failed.v1`.
2. **Hook and session events**, one-way commands that omniintelligence consumes, for example
   `onex.cmd.omniintelligence.claude-hook-event.v1` (consumed by its
   `node_claude_hook_event_effect`), `onex.cmd.omniintelligence.tool-content.v1` and
   `onex.cmd.omniintelligence.session-outcome.v1`. The full list is in `topics.py`.
3. **Manifest context.** `ManifestInjector` (`omniclaude.lib.core.manifest_injector`)
   gathers context for an agent's prompt from intelligence queries. Its query timeout
   defaults to 10000 ms.

```python
from omniclaude.lib.core.manifest_injector import ManifestInjector

async with ManifestInjector() as injector:
    manifest = await injector.generate_dynamic_manifest_async(correlation_id)
```

### Storage and the event bus

omniclaude reaches the event bus through `KAFKA_BOOTSTRAP_SERVERS`, with the consumer group
`KAFKA_GROUP_ID` (default `omniclaude-hooks`). It reaches PostgreSQL through
`OMNICLAUDE_DB_URL`, which takes precedence over the `POSTGRES_*` variables; tables such as
`agent_routing_decisions` are created by `omnibase_infra` migrations. It reaches the Qdrant
vector database through the `QDRANT_HOST`, `QDRANT_PORT` and `QDRANT_URL` variables.

## Where it lives

In the `omniclaude` repository: the settings that read these variables are in
`src/omniclaude/config/settings.py`, and the topic names are in
`src/omniclaude/hooks/topics.py`. The repository's `.env.example` and
`plugins/onex/.env.example` list the variables. `INTELLIGENCE_SERVICE_URL` (no default) is
the omniintelligence HTTP address, on port 8053.

## Current limits

- In `omniclaude`, the repository's `docker-compose.yml` is a minimal file for CI validation
  and local testing that starts `postgres`, `redis` and `phoenix` (a tracing UI), not an
  omniclaude service.
- In `omniclaude`, `ManifestInjector` returns a minimal manifest instead of failing when
  intelligence is disabled or a query times out.

## Related Documentation

- [omniclaude repo charter](omniclaude-repo-charter.md) — what code belongs in omniclaude
- [Agent routing architecture](agent-routing-architecture.md) — the routing pipeline
- [Event bus integration](event-bus-integration.md) — topics and the bus
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
