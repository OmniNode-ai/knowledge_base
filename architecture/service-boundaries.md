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
services it reaches and how it reaches them. What belongs in the omniclaude repository as
code is covered separately by the [omniclaude repo charter](omniclaude-repo-charter.md).

## What omniclaude is

omniclaude is the Claude Code plugin layer: lifecycle hooks, agent routing, skills and agent
definitions. It is a Python package (`omninode-claude`) plus plugin files under `plugins/`.
Business logic belongs in omnimarket nodes, not in omniclaude; see the charter.

## How it reaches other services

### omniintelligence

omniclaude uses omniintelligence in these ways:

1. **Code analysis**, request and reply over the bus: the request goes on
   `onex.cmd.omniintelligence.code-analysis.v1`, the result comes back on
   `onex.evt.omniintelligence.code-analysis-completed.v1` and a failure on
   `onex.evt.omniintelligence.code-analysis-failed.v1`.
2. **Hook and session events**, one-way commands that omniintelligence consumes, for example
   `onex.cmd.omniintelligence.claude-hook-event.v1` (consumed by its
   `node_claude_hook_event_effect`), `onex.cmd.omniintelligence.tool-content.v1` and
   `onex.cmd.omniintelligence.session-outcome.v1`. The full list is in
   `src/omniclaude/hooks/topics.py`.
3. **Manifest context.** `ManifestInjector` (`omniclaude.lib.core.manifest_injector`)
   gathers context for an agent's prompt from intelligence queries. Its query timeout
   defaults to 10000 ms.

```python
from omniclaude.lib.core.manifest_injector import ManifestInjector

async with ManifestInjector() as injector:
    manifest = await injector.generate_dynamic_manifest_async(correlation_id)
```

## Current limits

- In `omniclaude`, the repository's `docker-compose.yml` is a minimal file for CI validation
  and local testing that starts `postgres`, `redis` and `phoenix` (a tracing UI), not an
  omniclaude service.
- In `omniclaude`, `ManifestInjector` returns a minimal manifest instead of failing when
  intelligence is disabled.

## Related Documentation

- [omniclaude repo charter](omniclaude-repo-charter.md) — what code belongs in omniclaude
- [Agent routing architecture](agent-routing-architecture.md) — the routing pipeline
- [Event bus integration](event-bus-integration.md) — topics and the bus
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
