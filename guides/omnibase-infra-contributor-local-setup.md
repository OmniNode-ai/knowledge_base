---
type: guide
status: current
date: "2026-09-02"
title: "Contributor Local Setup"
topics: [omnibase-infra, contributor, local, setup]
refs: []
---

<!-- Migrated from omnibase_infra:docs/getting-started/contributor-local.md on 2026-09-02. -->

# Contributor Local Setup

This is the setup for working on the `omnibase_infra` repository itself: a clone with its
dependencies installed, the core Docker services running, and an event bus a node can
reach. It is not the product install. To use delegation with your own model, follow the
[Delegation quickstart](onex-plugin-quickstart.md) instead.

The six steps below are the `contributor_local` onboarding policy. They are kept by hand
here; the source they come from is described under
[Where these steps are defined](#where-these-steps-are-defined).

## 1. Check Python

Python 3.12 or later. `omnibase_infra` declares `requires-python = ">=3.12"` in its
`pyproject.toml`.

```bash
python3 --version
```

## 2. Install uv

Install [uv](https://docs.astral.sh/uv/), then check it is on your `PATH`:

```bash
uv --version
```

## 3. Install the repository and omnibase_core

In a clone of `omnibase_infra`, run `uv sync`. `omnibase_infra` lists `omnibase-core` as a
dependency, so `uv sync` installs it; you do not install it separately. Check that it
imports:

```bash
uv sync
uv run python -c "import omnibase_core; print('ok')"
```

## 4. Start the core Docker services

The core bundle is Postgres, Redpanda, Valkey, Keycloak and a secrets-store service
(`docker/catalog/bundles.yaml`, bundle `core`).

1. List the required variables that are still unset:

   ```bash
   uv run python -m omnibase_infra.docker.catalog.cli validate core
   ```

2. Start the bundle and look at what is running:

   ```bash
   make up
   make status
   ```

`make up` runs `uv run python -m omnibase_infra.docker.catalog.cli up core`. The catalog
command reads `~/.omnibase/.env` and then the repository `.env`, and refuses to start while
a required variable is unset.

## 5. Check the event bus

A quick check from the host:

```bash
uv run python -c "import socket; socket.create_connection(('localhost', 19092), 3); print('ok')"
```

The same check against port `5436` confirms Postgres from step 4.

## 6. Check the node's event bus client

```bash
uv run python -c "from omnibase_infra.event_bus.event_bus_kafka import EventBusKafka; print('ok')"
```

This proves the Kafka event bus client imports in your environment. It does not open a
connection; step 5 does that.

## Where these steps are defined

- **The graph.** `src/omnibase_infra/onboarding/graphs/canonical.yaml` in `omnibase_infra`
  declares each step.
- **The policy.** `src/omnibase_infra/onboarding/policies/contributor_local.yaml` targets the
  single capability `event_bus_connected`. `resolve_policy` in
  `onboarding/policy_resolver.py` walks back from that target and returns these six steps
  in dependency order.

## Related

- [Standalone Quickstart](omnibase-infra-standalone-quickstart.md): the three-step policy
  that stops after `omnibase_core` is installed.
- [Delegation quickstart](onex-plugin-quickstart.md): the product install.
