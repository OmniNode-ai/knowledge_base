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

The `omnibase-core` package does not put an `onex` command on your `PATH`; the
`omninode-onex` package does, and once you are signed in (`onex login`) it runs the same
command group. With the library alone, run that group as
`python -m omnibase_core.cli.cli_commands`, as below.

The `standalone_quickstart` onboarding policy ends here: its only target is the
`core_installed` capability.

## 4. Scaffold a node

```bash
uv run --no-project --python 3.12 --with omnibase-core \
  python -m omnibase_core.cli.cli_commands init my_project
cd my_project
uv run --no-project --python 3.12 --with omnibase-core \
  python -m omnibase_core.cli.cli_commands new node my_first_node --type compute
```

With `omninode-onex` installed and signed in, these are `onex init my_project` and
`onex new node my_first_node --type compute`. `--type` takes `compute`, `effect`,
`reducer` or `orchestrator`. `init` writes `pyproject.toml`, `src/my_project/`,
`tests/` and `contracts/`. `new node` writes the node under
`src/my_project/nodes/my_first_node/`. Run as a module, Python may print a `RuntimeWarning`
from `runpy` about `omnibase_core.cli.cli_commands` already being imported; the commands
still succeed. The node files are:

```text
contract.yaml
node_my_first_node_compute.py
handlers/handler_my_first_node.py
models/model_my_first_node_input.py
models/model_my_first_node_output.py
```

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

It prints `EnumWorkflowResult.COMPLETED`. It also writes a `RuntimeLocal DEGRADED BUS`
notice to stderr: the call above passes no bus backend, so the run uses the in-memory bus and
its event is recorded but not delivered anywhere. That is expected for a standalone run.

`onex run` is a different command: it runs one of a fixed set of built-in workflows, not a
contract you pass it.

## Where this is defined and tested

- **The onboarding graph.** `src/omnibase_infra/onboarding/graphs/canonical.yaml` in
  `omnibase_infra` lists the steps. The policy
  `onboarding/policies/standalone_quickstart.yaml` targets `core_installed`, and
  `tests/unit/onboarding/test_policy_resolver.py`
  (`test_standalone_quickstart_produces_3_steps`) resolves the `core_installed` capability the
  policy targets and asserts that the result is exactly `check_python`, `install_uv` and
  `install_core`.
- **The graph's scaffold steps.** The graph also holds `create_first_node` and
  `run_standalone_node`. The `standalone_quickstart` policy does not reach them; the
  `new_employee` policy does, through `first_node_running`. Their checks
  look for `my_first_node/node.py` and run `uv run python -m my_first_node.node --dry-run`.
  The current scaffold produces neither a `node.py` nor a `--dry-run` entry point, so use
  steps 4 and 5 above instead.
- **The scaffold.** `omnibase_core` registers `init` (`cli/cli_init.py`) and `new`
  (`cli/cli_new.py`) in `cli/cli_commands.py`. The test
  `tests/unit/cli/test_cli_new_scaffold_runnable.py` in `omnibase_core` runs `init`, then
  `new node`, for each of the four node types, executes the result through `RuntimeLocal`
  and requires `EnumWorkflowResult.COMPLETED` with no hand edits. It also checks that the
  generated contract binds its handler as `handler_routing.default_handler` in
  `module:ClassName` form and declares a `terminal_event`, and that the generated handler
  has the canonical `handle(self, request: Model...Input) -> Model...Output` signature.

## Related

- [Contributor Local Setup](omnibase-infra-contributor-local-setup.md): the policy that
  adds Docker services and the event bus.
- [Delegation quickstart](onex-plugin-quickstart.md): the product install.
