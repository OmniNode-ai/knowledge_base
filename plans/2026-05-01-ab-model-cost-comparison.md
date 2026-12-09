---
type: plan
status: completed
date: "2026-05-01"
title: "A/B model cost comparison: one task through several models, compared side by side"
topics: [cost, benchmarking, cli, omnimarket, model-routing]
summary: "Plans a command that runs one coding task through several models in parallel and prints tokens, cost, latency and an optional lint check for each, with local models at zero cost and cloud models priced per token from a declared registry. The ab-compare command and its three nodes shipped in omnimarket; the command calls the orchestrator in process rather than over the bus, and the details that changed are listed at the end."
---

# A/B model cost comparison

> **Completed.** The `ab-compare` command and the three nodes it planned shipped in `omnimarket`. The
> command runs the orchestrator in process, not through the event graph described below, and the
> model registry moved out of the package. [What was built](#what-was-built) at the end records the
> differences. The rest of this page is the plan as it was written on its date.

## Goal

Run one coding task through several language models at once and show their cost, speed and quality
side by side. A model served on the user's own hardware costs nothing per token; a cloud model costs
what its declared price says. Token counts come from what each API reports, not from an estimate.

The comparison runs on the ONEX runtime rather than as a standalone script: a thin command publishes
a start command, an orchestrator fans the task out, an effect does each model call, and a reducer
assembles the comparison. On a laptop with no broker, `RuntimeLocal` runs the same node graph on its
in-memory bus; on a deployment with a broker, the same nodes run as long-lived consumers.

## Architecture

```text
command (thin): ab-compare --task "..." --models all

ORCHESTRATOR  node_ab_compare_orchestrator
  reads the model registry, skips models it cannot reach or has no key for,
  fans out one inference request per available model, in parallel

EFFECT        node_ab_inference_effect
  calls one model endpoint, measures prompt tokens, completion tokens and latency

REDUCER       node_ab_compare_reducer
  collects every result for the run's correlation id, prices each row,
  emits the completed comparison

the command reads the terminal payload and prints a table, or JSON
```

| Topic | Direction | Node |
|---|---|---|
| `onex.cmd.omnimarket.ab-compare-start.v1` | subscribe | orchestrator |
| `onex.cmd.omnimarket.ab-inference-requested.v1` | publish, subscribe | orchestrator to effect |
| `onex.evt.omnimarket.ab-inference-completed.v1` | publish, subscribe | effect to reducer |
| `onex.evt.omnimarket.ab-compare-completed.v1` | publish (terminal) | reducer |

When the graph runs locally, the orchestrator calls the effect and the reducer directly in process
instead of through the bus. The reducer's logic is the same on both paths: a pure function of the
collected results.

## The model registry

The models to compare are declared in a YAML registry next to the orchestrator, not in Python. Each
entry names:

- an `id` and a display name;
- the environment variable that supplies the endpoint, and the one that supplies the served model id,
  so no endpoint is written into source;
- a `protocol`: `openai_compatible` for any OpenAI-compatible server, or `anthropic` for the
  Anthropic SDK;
- `cost_per_1k_input` and `cost_per_1k_output`, zero for a local model;
- `location` (`local` or `cloud`) and the context window;
- for a cloud model, `requires_key`, the environment variable holding its API key.

A workflow contract next to the existing ones points `RuntimeLocal` at the orchestrator's handler
and input model and names the terminal event, so the comparison can run through the local runtime.

## The nodes

**Orchestrator.** It loads the registry, resolves each model's endpoint and model id from the
environment, skips a cloud model whose key variable is unset, and probes a local model's health path
with a two-second timeout, skipping it if unreachable. `"all"` selects every available model;
otherwise the request names a subset. It then fans out one call per model with `asyncio.gather`, or
publishes one inference command per model on the bus.

**Effect.** It dispatches on the model's protocol: a chat-completions POST for an OpenAI-compatible
server, reading `usage.prompt_tokens` and `usage.completion_tokens`, or a Messages API call through the
Anthropic SDK (imported only when used), reading `usage.input_tokens` and `usage.output_tokens`. It
measures wall-clock latency. A timeout or connection error returns a result with the error set and
zero tokens; the effect never raises.

**Reducer.** It groups results by correlation id. When every expected result has arrived, or the run
times out, it prices each row as

```text
cost = (prompt_tokens × cost_per_1k_input + completion_tokens × cost_per_1k_output) / 1000
```

sorts the rows by cost, and computes the saving against the cloud cost. An optional quality check runs
`ruff` over code output and records pass or fail; it is off unless `--quality-check` is given.

**Command.** `ab-compare` takes `--task` (required), `--models` (default `all`), `--quality-check`,
`--output table|json` and `--backend inmemory|kafka`. It builds the start command with a fresh UUID
correlation id, runs the workflow, and prints a table of model, tokens, cost, time and quality, with a
savings line at the bottom.

**Cost events.** After a comparison, one event per model goes to the platform's existing LLM-call
cost topic, in the schema the cost projection already reads, marked as measured usage. The call id
`ab-compare-{correlation_id}-{model_key}` makes a replay a no-op, so the existing cost projections
pick up comparison runs without any change.

## Design properties

- **Local and broker modes run the same graph.** `RuntimeLocal` on the in-memory bus needs no broker
  and no containers; the broker path uses the same contracts.
- **Measured, not estimated.** Token counts come from the API's `usage` field. If an API omits usage,
  the row says so instead of guessing.
- **Order does not matter.** Results arrive in any order; the reducer collects by correlation id.
- **Node roles stay separate.** The orchestrator fans out, the effect does the I/O, the reducer
  materializes.
- **Nothing hardcoded in Python.** Endpoints, model ids and prices live in the registry; topics live in
  the contracts.

## Tests planned

A golden-chain test runs the whole workflow through `RuntimeLocal` with two fake models and an
injected fake client, and asserts that the run completes, that the local row costs zero, that the
cloud row matches the cost formula, and that the saving is right. Further tests cover a model with an
unreachable endpoint (skipped, not failed), a model with a missing key (skipped), and a single model
requested by name. The effect has tests for both protocols and for a timeout; the reducer has a pure
test of pricing, ordering and savings. A final run against at least one real model shows the table
with real token counts.

## What was built

Checked against the public source of `omnimarket` and `omnibase_infra` in December 2026. No knowledge
base page documents the command yet.

**Built:**

- The `ab-compare` command (`omnimarket.cli.cli_ab_compare`) with `--task`, `--models`,
  `--system-prompt`, `--quality-check` and `--output table|json`. It exits 0 when the comparison is
  complete or partial and 1 otherwise.
- The three nodes, each with a contract, metadata, handler and tests, registered under the
  `onex.nodes` entry-point group: `node_ab_compare_orchestrator`, `node_ab_inference_effect` and
  `node_ab_compare_reducer`. Their contracts declare the four topics above.
- The cost formula, the sort by cost, and the optional quality check, which runs
  `ruff check --select=E,F` on the output.
- The workflow contract `ab_compare_workflow.yaml` at the root of the `omnimarket` repository, naming
  the orchestrator's handler, its input model and the terminal event.
- A later companion command, `ab-compare-suite`, runs several comparisons and aggregates the results
  per model. It was not part of this plan.

**Built differently:**

- **The command runs the orchestrator in process.** `ab-compare` constructs the orchestrator handler
  and awaits it directly. It does not go through `RuntimeLocal` or the bus, and it has no `--backend`
  option.
- **The orchestrator does the model calls and the pricing itself.** It calls the OpenAI-compatible
  inference handler from `omnibase_infra` for every model in parallel, prices the rows and sorts them.
  The effect and reducer nodes exist and are tested, but the command's path does not use them.
- **Only OpenAI-compatible models run.** The orchestrator skips any other protocol, so the Anthropic
  SDK path exists only in the separate effect node.
- **No health probe.** A model is skipped when its key, endpoint or model id is not set. A model
  that is set but unreachable is still called, and a call that raises becomes an error row. A requested model that the registry does not
  declare is refused and listed separately, and the result's status is `COMPLETED`, `PARTIAL`,
  `FAILED` or `REFUSED`.
- **The savings line compares rows with each other.** The table's saving is the most expensive
  successful row minus the cheapest, labelled "SAVINGS vs most expensive".
- **The registry left the package.** The packaged registry is neutral: it declares no endpoint and
  no served model id, so a model runs only when environment variables supply both. A deployment supplies its own registry,
  either as a file named by `ONEX_AB_COMPARE_MODELS_REGISTRY` or as an overlay file for
  `node_ab_compare_orchestrator` under a root listed in `ONEX_SKILL_OVERLAY_ROOTS`.

**Not built:**

- The cost events to the LLM-call cost topic. Neither the command nor the orchestrator publishes them,
  so comparison runs do not appear in the cost projections.
- Running the comparison as a workflow by name. The workflow contract exists, but the `onex run`
  command today runs only the platform's built-in harness workflows; see the
  [local workflow runner plan](2026-04-04-local-workflow-runner.md).
