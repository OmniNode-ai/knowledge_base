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

In a clone of `omnibase_infra`:

```bash
uv sync && uv run pre-commit install
```

`pre-commit` is a development dependency, so `uv sync` puts it in the project's virtual
environment, not on your `PATH`; `uv run` finds it there. `omnibase_infra` lists `omnibase-core` as a dependency, so `uv sync` installs it; you do not
install it separately. Check that it imports:

```bash
uv run python -c "import omnibase_core; print('ok')"
```

## 4. Start the core Docker services

The core bundle is Postgres, Redpanda, Valkey, Keycloak and a secrets-store service
(`docker/catalog/bundles.yaml`, bundle `core`). Docker must be installed and running; the
Makefile's `_check-docker` step stops with an install hint if Docker is missing and a start
hint if the daemon is not running.

1. Create the environment file. `scripts/generate-local-env.sh` writes one with generated
   secrets to `~/.omnibase/.env`. To do it by hand, copy `.env.example` at the repository
   root to `.env` and replace every placeholder: `POSTGRES_PASSWORD`, `VALKEY_PASSWORD`, and
   the secrets store's encryption key, auth secret and Redis URL (the URL repeats the Valkey
   password). The comments in the file give the `openssl rand` command for each password and
   secret. The core
   bundle lists the encryption key and auth secret in its `inject_required_env`; the service
   manifests under `docker/catalog/services/` require the others.
2. List anything still missing:

   ```bash
   uv run python -m omnibase_infra.docker.catalog.cli validate core
   ```

3. Start the bundle and look at what is running:

   ```bash
   make up
   make status
   ```

`make up` runs `uv run python -m omnibase_infra.docker.catalog.cli up core`. The catalog
command reads `~/.omnibase/.env` and then the repository `.env`, renders a compose project
holding only the bundle's services, and refuses to start while a required variable is
unset. Running `docker compose -f docker/docker-compose.infra.yml up -d` directly is
harder: Compose interpolates every service in that file, the profile-gated runtime
services included, so it stops on dozens of required variables the core services never
use.

Postgres listens on host port `5436` (`ports.external` in
`docker/catalog/services/postgres.yaml`); containers reach it as `postgres:5432`.

## 5. Check the event bus

Redpanda listens on host port `19092` (`ports.external` in
`docker/catalog/services/redpanda.yaml`); containers use `redpanda:9092`. A quick check from the host:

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

The onboarding graph's own check for this step,
`from omnibase_infra.event_bus import get_bus`, fails with `ImportError`: `omnibase_infra`
defines no `get_bus`. Use the command above until the graph is corrected.

## Where these steps are defined

- **The graph.** `src/omnibase_infra/onboarding/graphs/canonical.yaml` in `omnibase_infra`
  declares each step with the capabilities it needs and produces, an estimated duration,
  and a `verification` block (`check_type` and `target`).
- **The policy.** `src/omnibase_infra/onboarding/policies/contributor_local.yaml` targets the
  single capability `event_bus_connected`. `resolve_policy` in
  `onboarding/policy_resolver.py` walks back from that target and returns these six steps
  in dependency order: `check_python`, `install_uv`, `install_core`, `check_docker_infra`,
  `check_event_bus`, `check_node_bus_connection`.
- **The checks.** `src/omnibase_infra/probes/verification_executor.py` runs each
  verification. It supports `command_exit_0`, `file_exists`, `tcp_probe`, `http_health`,
  `python_import` and `gateway_attach`, and expands `${VAR}` in a target from the
  environment. The graph's Postgres and Redpanda probes target
  `${POSTGRES_HOST}:${POSTGRES_PORT}` and `${REDPANDA_HOST}:${REDPANDA_PORT}`, so set those
  four variables (`localhost`, `5436`, `localhost`, `19092`) before you run the probes; an
  unset variable raises `KeyError`.
- **The node.** `node_onboarding_orchestrator` (`ORCHESTRATOR_GENERIC`) runs the graph. With
  no `policy_name` its handler takes the graph path: resolve the target capabilities, run
  the steps' verifications in order, and report `verified_capabilities` and
  `unmet_capabilities`. After a failed step the rest are skipped, not run, unless the input
  sets `continue_on_failure`. It
  subscribes to `onex.cmd.omnibase-infra.onboarding-start.v1`.
- **The tests.** `tests/unit/onboarding/test_policy_resolver.py`
  (`test_contributor_local`) resolves the `event_bus_connected` capability the policy
  targets and asserts that the result includes `check_python` and
  `check_node_bus_connection` and leaves out `check_omnidash`.

`scripts/generate_onboarding_docs.py` was written to render the policies to markdown, with
a `--check` mode, but it now stops with `UnsatisfiableTargetError` on a policy whose target
no graph step produces. No CI job or pre-commit hook runs it, and the files it wrote are no
longer in the repository. That is why this page is maintained by hand. The integration test
`tests/integration/onboarding/test_onboarding_verification_semantics.py` runs the
`event_bus_connected` target this policy names with the check executor stubbed out and
asserts the `get_bus` command as written, so it passes while the command fails.

## Related

- [Standalone Quickstart](omnibase-infra-standalone-quickstart.md): the three-step policy
  that stops after `omnibase_core` is installed.
- [Delegation quickstart](onex-plugin-quickstart.md): the product install.
