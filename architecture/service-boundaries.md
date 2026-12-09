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
Its hooks run inside the coding agent's process.

- Its only console scripts are `omniclaude-emit` (`omniclaude.hooks.cli_emit:main`) and
  `omni-patterns` (`omniclaude.cli.patterns:main`), declared in `pyproject.toml`.
- The package also declares ONEX nodes (`onex.nodes` entry points) and a `PluginClaude`
  domain plugin (`onex.domain_plugins`) for an ONEX runtime to load, and a
  `python -m omniclaude.runtime start` entrypoint.
- The repository's `docker-compose.yml` is a minimal file for CI validation and local
  testing. It starts `postgres`, `redis` and `phoenix` (a tracing UI), not an omniclaude
  service.
- Business logic belongs in omnimarket nodes, not in omniclaude; see the charter.

Everything else omniclaude talks to is owned and deployed elsewhere.

## What omniclaude depends on

| Dependency | Owned by | How omniclaude reaches it | Needed? |
|---|---|---|---|
| Kafka-compatible event bus | the deployment | `KAFKA_BOOTSTRAP_SERVERS` | Only for event routing, intelligence requests and event emission. |
| Agent routing service | outside omniclaude | request and reply over the bus | Optional: falls back to local routing. |
| omniintelligence | `omniintelligence` | commands and events over the bus; HTTP (`INTELLIGENCE_SERVICE_URL`), for example `GET /health` | Optional in the settings; see [omniintelligence](#omniintelligence). |
| PostgreSQL | the deployment; tables such as `agent_routing_decisions` are created by `omnibase_infra` migrations | `OMNICLAUDE_DB_URL` or `POSTGRES_*` | Off by default (`ENABLE_POSTGRES=false`). |
| Qdrant vector database | the deployment | `QDRANT_HOST`, `QDRANT_PORT`, `QDRANT_URL` | Off by default (`ENABLE_QDRANT=false`). |

omniclaude's settings (`src/omniclaude/config/settings.py`) default every one of these to
off or unset. The settings also treat PostgreSQL as active when `OMNICLAUDE_DB_URL` or
`POSTGRES_HOST` is set, and Qdrant as active when `QDRANT_URL` or `QDRANT_HOST` is set, even
with the enable flag false.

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
request timeout is 5000 ms. The convenience function `route_via_events()` (with its default
`fallback_to_local=True`) uses the in-process `AgentRouter` when `USE_EVENT_ROUTING` is false
(the default) or when the event request fails, and raises only if both fail.

No repository among omnibase_core, omnibase_spi, omnibase_infra, omnimemory, omnimarket,
omniintelligence, omniclaude and omnidash declares a subscriber to the request topic, so the
service that answers routing requests is not in any of them. `omnibase_infra` provisions the
request and completed topics on the broker through its `services/topics.yaml`; the failed
topic is not in that file. The routing pipeline itself is described in
[Agent routing architecture](agent-routing-architecture.md).

## omniintelligence

omniintelligence runs its capabilities as ONEX nodes on the event bus. It also has a
FastAPI app (`omniintelligence.api.app:create_app`) with `GET /health` and a patterns
router; the `api` stage of its container image serves it on port 8053, and that image's
health check calls `/health`.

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

In the settings, `INTELLIGENCE_SERVICE_URL` is optional, and when it is not set the
intelligence features are off. The plugin's `user-prompt-submit.sh` hook script is stricter:
outside lite mode it requires the variable (`${INTELLIGENCE_SERVICE_URL:?...}`), so set it
when you run the plugin in full mode.

## Events omniclaude publishes for observability

omniclaude publishes its own observability events under `onex.evt.omniclaude.*.v1`, for
example `onex.evt.omniclaude.agent-actions.v1`,
`onex.evt.omniclaude.performance-metrics.v1`, `onex.evt.omniclaude.agent-transformation.v1`
and `onex.evt.omniclaude.session-outcome.v1`; the full list is in `topics.py`.

## Configuration

All endpoints come from environment variables; the repository's `.env.example` and
`plugins/onex/.env.example` list them. The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | none | Broker address, `host:port`. |
| `KAFKA_GROUP_ID` | `omniclaude-hooks` | Consumer group. |
| `REQUEST_TIMEOUT_MS` | `5000` | Request timeout for bus calls (100 to 60000). |
| `USE_EVENT_ROUTING` | `false` | Route agents over the bus instead of locally. |
| `ENABLE_POSTGRES` | `false` | Turn on the database connection (also inferred from `OMNICLAUDE_DB_URL` or `POSTGRES_HOST`). |
| `OMNICLAUDE_DB_URL` | none | Full database URL; takes precedence over `POSTGRES_*`. |
| `ENABLE_QDRANT` | `false` | Turn on the vector database. |
| `INTELLIGENCE_SERVICE_URL` | none | omniintelligence HTTP address (port 8053). |

The plugin's example file sets local values (`KAFKA_BOOTSTRAP_SERVERS=localhost:19092`,
`INTELLIGENCE_SERVICE_URL=http://localhost:8053`, `KAFKA_ENABLE_INTELLIGENCE=true`,
`ENABLE_REAL_TIME_EVENTS=true`) for a developer running the stack on one machine.

## How the boundary shows in the code

- **Services are changed in the repository that owns them.** omniclaude does not carry a
  copy of omniintelligence. The one routing implementation inside omniclaude is the local
  `AgentRouter`, the fallback for the event route.
- **Other services are reached by topic or by a configured URL.** The code-analysis and hook
  events go over the bus; the health checks and some hook calls use
  `INTELLIGENCE_SERVICE_URL`.
- **Endpoints come from settings.** Hosts, ports and URLs are read from the environment
  through `src/omniclaude/config/settings.py` and default to empty or off. A few plugin
  scripts carry their own fallback, such as `http://localhost:8053` in the capability probe.
- **Failure is soft where a fallback exists.** Routing falls back to the local router and the
  manifest to a minimal one.
- **Secrets stay out of the repository.** `.env.example` lists variable names with no
  secret values; real values go in an uncommitted `.env` or a secret store.

## Related Documentation

- [omniclaude repo charter](omniclaude-repo-charter.md) — what code belongs in omniclaude
- [Agent routing architecture](agent-routing-architecture.md) — the routing pipeline
- [Event bus integration](event-bus-integration.md) — topics and the bus
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
