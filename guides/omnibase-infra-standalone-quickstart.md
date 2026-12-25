---
type: guide
status: current
date: "2026-09-02"
title: "Standalone Quickstart"
topics: [omnibase-infra, standalone, quickstart]
refs: []
---

<!-- Migrated from omnibase_infra:docs/getting-started/standalone-quickstart.md on 2026-09-02. -->

# Standalone Quickstart

This quickstart installs the ONEX core library, `omnibase_core`, scaffolds a node and runs
it in-process, with no Docker, Kafka or Postgres. It is for developers who want to build
on the library. It is not the product install: to use delegation with your own model,
follow the [Delegation quickstart](onex-plugin-quickstart.md), which installs the `onex`
command with `uv tool install --python 3.12 --no-build omninode-onex`.

## 1. Check Python

Python 3.12 or later.

```bash
python3 --version
```

## 2. Install uv

Install [uv](https://docs.astral.sh/uv/), then:

```bash
uv --version
```

## 3. Install omnibase_core

The package on PyPI is `omnibase-core`. To check that it installs and imports without
creating a project:

```bash
uv run --no-project --python 3.12 --with omnibase-core python -c "import omnibase_core; print('ok')"
```

## 4. Scaffold a node

```bash
uv run --no-project --python 3.12 --with omnibase-core \
  python -m omnibase_core.cli.cli_commands init my_project
cd my_project
uv run --no-project --python 3.12 --with omnibase-core \
  python -m omnibase_core.cli.cli_commands new node my_first_node --type compute
```

`--type` takes `compute`, `effect`, `reducer` or `orchestrator`. `init` writes
`pyproject.toml`, `src/my_project/`, `tests/` and `contracts/`. `new node` writes the node
under `src/my_project/nodes/my_first_node/`. Run as a module, Python may print a
`RuntimeWarning` from `runpy` about `omnibase_core.cli.cli_commands` already being
imported; the commands still succeed.

## 5. Run the node in-process

`RuntimeLocal` loads the contract, binds the handler it names and runs it on the in-memory
bus. From `my_project`:

```bash
PYTHONPATH=src uv run --no-project --python 3.12 --with omnibase-core python -c "
from pathlib import Path
from omnibase_core.runtime.runtime_local import RuntimeLocal
print(RuntimeLocal(Path('src/my_project/nodes/my_first_node/contract.yaml'),
                   state_root=Path('.onex_state')).run())"
```

It prints `EnumWorkflowResult.COMPLETED`.

## Related

- [Contributor Local Setup](omnibase-infra-contributor-local-setup.md): the policy that
  adds Docker services and the event bus.
- [Delegation quickstart](onex-plugin-quickstart.md): the product install.
