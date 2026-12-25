---
type: plan
status: completed
date: "2026-04-04"
title: "Local workflow runner: finishing RuntimeLocal so a workflow runs with no infrastructure"
topics: [runtime, local-first, event-bus, cli, workflows]
refs:
  - guides/omnibase-core-first-node.md
  - guides/combining-deployment-tiers.md
  - guides/getting-started-local.md
summary: "Plans the completion of RuntimeLocal in omnibase_core so a workflow contract runs in one process on an in-memory bus, with no broker, database or container runtime, and reports its outcome as a JSON file and an exit code. RuntimeLocal shipped and is the local runtime the guides use; the command-line shape changed, and the details are listed at the end."
---

# Local workflow runner

> **Completed.** `RuntimeLocal` in `omnibase_core` runs workflow contracts in process on the in-memory
> bus, and it is the local runtime the [first-node guide](../guides/omnibase-core-first-node.md) uses.
> The command that runs a contract today is not the one this plan describes, and one part was not
> built; [What was built](#what-was-built) at the end records both. The rest of this page is the plan
> as it was written on its date.

## Problem

Running an ONEX workflow needed the full deployed stack: a message broker, a database and a
container runtime. `RuntimeLocal`, the in-process runtime in `omnibase_core`, existed only as a
skeleton. It loaded a workflow contract and logged what it would do next, but the steps after loading
(creating the bus, wiring the handler, publishing the first command, waiting for the terminal event)
did nothing. A developer could not run a multi-node workflow on a laptop, and a skill that wanted to
run one had to publish to a broker and watch for progress.

## Design

Finish `RuntimeLocal` so that it runs a workflow contract end to end in one process:

1. Load the workflow contract and read its `terminal_event` topic. A contract without one fails.
2. Create an `EventBusInmemory` and subscribe to the terminal topic.
3. Resolve the entry handler from the contract's `handler.module` and `handler.class`, and import it.
4. Build the initial payload by importing and instantiating the contract's `handler.input_model`.
5. Await the handler's `handle()` with that payload.
6. Write the result to `<state_root>/workflow_result.json` and map the outcome to an exit code.

The workflow contract carries everything the runtime needs: the workflow id, the initial command
topic, the terminal event, the entry handler and its input model, the nodes taking part, and the event
flow between them. Its shape followed the existing compliance workflow contract in `omnibase_core`:

```yaml
workflow_id: example_workflow
contract_version: {major: 1, minor: 0, patch: 0}
node_type: workflow
description: An example multi-node workflow.

initial_command: onex.cmd.example.workflow-start.v1
terminal_event: onex.evt.example.workflow-completed.v1

handler:
  class: HandlerExampleOrchestrator
  module: example_package.nodes.node_example_orchestrator.handlers.handler_example_orchestrator
  input_model:
    class: ModelExampleStartCommand
    module: example_package.nodes.node_example_orchestrator.models.model_example_start_command

nodes:
  - node_example_orchestrator
  - node_example_reducer
  - node_example_effect

event_flow:
  - source: initial_command
    target: node_example_orchestrator
    topic: onex.cmd.example.workflow-start.v1
  - source: node_example_orchestrator
    target: node_example_reducer
    topic: internal   # called directly by the orchestrator, not via the bus
  - source: node_example_orchestrator
    target: terminal
    topic: onex.evt.example.workflow-completed.v1
```

The result maps to exit codes the shell and CI can read: `COMPLETED` is 0, `FAILED` and `TIMEOUT`
are 1, and `PARTIAL` (some evidence written, no terminal event) is 3.

**Why not reuse the deployed runtime host.** The existing runtime host process in `omnibase_infra`
was the reference implementation, but it is tightly coupled to the broker, to service discovery and to
containers. `RuntimeLocal` is the zero-dependency alternative, and it was to import nothing from the
broker, the database or the container tooling.

## Command line and discovery

A `run` subcommand of `onex` would take a workflow contract path and run it through `RuntimeLocal`:

```text
onex run <workflow.yaml> [--timeout SECONDS] [--state-root DIR] [--backend key=value ...]
```

`--timeout` defaults to 300 seconds, `--state-root` to `.onex_state`, and `--backend` overrides a
backend by key (for example `event_bus=inmemory`). A missing workflow file exits non-zero. The command
exits with the runtime's exit code.

Packages would also register their workflow contracts under an `onex.workflows` entry-point group,
so a later `onex run <name>` could find a workflow by name instead of by path.

## Proof

An integration test would run a real multi-node workflow through `RuntimeLocal`, with placeholder
data so every phase succeeds trivially, and assert that the run reaches `COMPLETED`, that
`workflow_result.json` exists and holds the workflow's result model, and that nothing needs a broker,
a database or a container. The test had to finish in under ten seconds. A final run from the command
line had to exit 0 and leave a readable result file.

## What was built

Checked against the public source of `omnibase_core` and `omnibase_infra` in December 2026.

**Built, and extended since:**

- `RuntimeLocal` is in `omnibase_core` at `src/omnibase_core/runtime/runtime_local.py`. It loads the
  workflow contract, creates the event bus, resolves the handler, builds the input and writes
  `<state_root>/workflow_result.json` with the `result` and `exit_code`. The exit-code mapping is the
  one above: 0 for completed, 1 for failed or timed out, 3 for partial.
- The bus is `EventBusInmemory` unless a backend override asks for `event_bus=kafka`. The Kafka bus is
  found through the `onex.backends` entry-point group, because `omnibase_core` may not import
  `omnibase_infra`, and any other value is refused rather than silently falling back. The
  [combining tiers guide](../guides/combining-deployment-tiers.md) explains this boundary.
- The handler can come from `handler_routing.default_handler` as well as from `handler.module` and
  `handler.class`. A contract that declares `handler_routing` entries runs on an event-driven path
  that wires each handler to its input topic. A contract with a handler but no terminal event runs its
  handler directly.
- The initial payload can be read from a JSON input file and validated against the input model,
  instead of being built from the model's defaults.
- `workflow_result.json` also records a run id, whether the handlers ran in this process, the
  correlation id that reached the bus, and a reading of what happened to the bus's events.

**Built differently:**

- **The `onex run` name moved.** A `run` command that took a workflow path was added at the time.
  Today `onex run` runs one of the platform's built-in harness workflows by name (`delegation` or
  `sea`) and takes no contract path. A contract is run through `RuntimeLocal` by
  `onex node <node_name>` from `omnibase_infra`, which takes `--contract`, `--input`, `--state-root`,
  `--backend` and `--timeout`, or from Python, as the
  [first-node guide](../guides/omnibase-core-first-node.md#step-8-validate-and-run-the-node) shows.
  [Building on the ONEX runtime](../guides/getting-started-local.md) covers the harness workflows and
  the Python route.
- **Delegation runs through it.** `onex delegate` runs the delegation node through `RuntimeLocal`
  in its own process.

**Not built:**

- The `onex.workflows` entry-point group. No package registers workflows under it, and no command
  resolves a workflow by name that way.
