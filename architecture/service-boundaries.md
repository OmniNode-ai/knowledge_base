---
type: architecture
status: accepted
date: "2026-08-25"
title: "Service Ownership & Boundaries"
topics: ["omniclaude", "service-boundaries", "omniintelligence"]
refs: []
---

# Service Ownership & Boundaries

This page describes where `omniclaude` stops and other services begin at runtime: what
omniclaude runs itself, which services it reaches, how it reaches them, and how each
connection is configured. What belongs in the omniclaude repository as code is covered
separately by the [omniclaude repo charter](omniclaude-repo-charter.md).

## What omniclaude is

omniclaude is the Claude Code plugin layer: lifecycle hooks, agent routing, skills and agent
definitions. It is a Python package (`omninode-claude`) plus plugin files under `plugins/`.
It runs inside the coding agent's process and its hooks; it owns no standing service.

- Its only console scripts are `omniclaude-emit` (`omniclaude.hooks.cli_emit:main`) and
  `omni-patterns` (`omniclaude.cli.patterns:main`), declared in `pyproject.toml`.
- The repository's `docker-compose.yml` is a minimal file for CI validation and local
  testing. It starts `postgres`, `redis` and `phoenix` (a tracing UI), not an omniclaude
  service.
- Business logic belongs in omnimarket nodes, not in omniclaude; see the charter.

Everything else omniclaude talks to is owned and deployed elsewhere.

## What omniclaude depends on

| Dependency | Owned by | How omniclaude reaches it | Needed? |
|---|---|---|---|
| Kafka-compatible event bus | the deployment | `KAFKA_BOOTSTRAP_SERVERS` | Only for event routing and event emission. |
| Agent routing service | outside omniclaude | request and reply over the bus | Optional: falls back to local routing. |
| omniintelligence | `omniintelligence` | commands and events over the bus; HTTP `GET /health` | Optional. |
| PostgreSQL | the deployment; tables such as `agent_routing_decisions` are created by `omnibase_infra` migrations | `OMNICLAUDE_DB_URL` or `POSTGRES_*` | Off by default (`ENABLE_POSTGRES=false`). |
| Qdrant vector database | the deployment | `QDRANT_HOST`, `QDRANT_PORT`, `QDRANT_URL` | Off by default (`ENABLE_QDRANT=false`). |

omniclaude's settings (`src/omniclaude/config/settings.py`) default every one of these to
off or unset, so the plugin runs with reduced function and does not fail when none is
available.

## Agent routing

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
request timeout is 5000 ms. The convenience function `route_via_events()` falls back to the
in-process `AgentRouter` when `USE_EVENT_ROUTING` is false (the default) or when the event
request fails, and raises only if both fail.

The service that answers routing requests is not in omniclaude or in the other public
repositories; `omnibase_infra` provisions the two routing topics on the broker through its
`services/topics.yaml`. The routing pipeline itself is described in
[Agent routing architecture](agent-routing-architecture.md).

## omniintelligence

omniintelligence runs its capabilities as ONEX nodes on the event bus. It also serves a
FastAPI app (`omniintelligence.api.app:create_app`) on port 8053, with `GET /health`
and a patterns router; its container health check calls `/health`.

omniclaude reaches it in three ways.

**Code analysis**, request and reply over the bus, with topics defined in
`src/omniclaude/lib/config/intelligence_config.py` and consumed by omniintelligence's
`node_intelligence_orchestrator`:

| Topic | Direction |
|---|---|
| `onex.cmd.omniintelligence.code-analysis.v1` | request |
| `onex.evt.omniintelligence.code-analysis-completed.v1` | result |
| `onex.evt.omniintelligence.code-analysis-failed.v1` | failure |

**Hook and session events**, one-way commands that omniintelligence consumes, for example
`onex.cmd.omniintelligence.claude-hook-event.v1` (consumed by its
`node_claude_hook_event_effect`), `onex.cmd.omniintelligence.tool-content.v1` and
`onex.cmd.omniintelligence.session-outcome.v1`. The full list is in `topics.py`.

**Manifest context.** `ManifestInjector` (`omniclaude.lib.core.manifest_injector`) gathers
context for an agent's prompt from intelligence queries. Its query timeout defaults to
10000 ms, and when intelligence is disabled or a query times out it returns a minimal
manifest instead of failing:

```python
from omniclaude.lib.core.manifest_injector import ManifestInjector

async with ManifestInjector() as injector:
    manifest = await injector.generate_dynamic_manifest_async(correlation_id)
```

`INTELLIGENCE_SERVICE_URL` is optional; when it is not set, intelligence features are off.

## Events omniclaude publishes for observability

omniclaude publishes its own observability events under `onex.evt.omniclaude.*.v1`, for
example `onex.evt.omniclaude.agent-actions.v1`,
`onex.evt.omniclaude.performance-metrics.v1`, `onex.evt.omniclaude.agent-transformation.v1`
and `onex.evt.omniclaude.session-outcome.v1`. omniclaude publishes them and does not depend on
who reads them.

## Configuration

All endpoints come from environment variables; the repository's `.env.example` and
`plugins/onex/.env.example` list them. The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | none | Broker address, `host:port`. |
| `KAFKA_GROUP_ID` | `omniclaude-hooks` | Consumer group. |
| `KAFKA_REQUEST_TIMEOUT_MS` | `5000` | Request timeout for bus calls. |
| `USE_EVENT_ROUTING` | `false` | Route agents over the bus instead of locally. |
| `ENABLE_POSTGRES` | `false` | Turn on the database connection. |
| `OMNICLAUDE_DB_URL` | none | Full database URL; takes precedence over `POSTGRES_*`. |
| `ENABLE_QDRANT` | `false` | Turn on the vector database. |
| `INTELLIGENCE_SERVICE_URL` | none | omniintelligence HTTP address (port 8053). |

The plugin's example file sets local values (`KAFKA_BOOTSTRAP_SERVERS=localhost:19092`,
`INTELLIGENCE_SERVICE_URL=http://localhost:8053`, `KAFKA_ENABLE_INTELLIGENCE=true`,
`ENABLE_REAL_TIME_EVENTS=true`) for a developer running the stack on one machine.

## Rules at the boundary

- **Change a service in the repository that owns it.** omniclaude does not carry copies of
  omniintelligence or routing logic; it calls them over the bus.
- **Reach other services by topic, not by their internals.** Do not query another
  service's database tables or call its internal HTTP routes from omniclaude; publish the
  command it consumes.
- **Never hard-code an endpoint.** Read hosts, ports and URLs from settings, which read the
  environment.
- **Degrade, do not fail.** Every external dependency is optional, and each client above
  has a fallback (local routing, a minimal manifest). New integrations should follow the
  same pattern.
- **Keep secrets out of the repository.** `.env.example` holds empty values; real values go
  in an uncommitted `.env` or a secret store.

## Related Documentation

- [omniclaude repo charter](omniclaude-repo-charter.md) — what code belongs in omniclaude
- [Agent routing architecture](agent-routing-architecture.md) — the routing pipeline
- [Event bus integration](event-bus-integration.md) — topics and the bus
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
