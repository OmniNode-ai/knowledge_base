---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Runtime Complexity Must Be Isolated"
topics: [runtime-isolation]
refs: [doctrine/evidence-is-first-class-output.md, doctrine/truth-must-be-proven.md, doctrine/ingestion-and-interpretation-separate.md]
---

# Runtime Complexity Must Be Isolated

Complexity belongs in controlled layers:

- event ingestion
- runtime orchestration
- projection services
- contract validation
- evidence generation

Complexity must not leak into:

- clients
- duplicated service logic
- uncontracted scripts
- dashboard-only state

Mocks and simulations:

- are valid for unit validation
- do not prove system truth

Truth requires the applicable proof mode:

- replay validation
- contract validation
- static validation
- runtime evidence where the claim is runtime-dependent

## What this means in practice

The hard parts of the platform, consuming the event stream, wiring handlers, building projections, checking contracts and producing evidence, live in a few owned layers, and everything around them stays thin. [Repository Map and Runtime Concepts](../architecture/repository-map-and-runtime-concepts.md) maps the layers to repositories: the event bus, runtime host and dispatch path in `omnibase_infra`, product behaviour in `omnimarket` nodes, the dashboard as a renderer of projections, and `omniclaude` as "shims and contracts only".

A developer adds a capability as a node, a `contract.yaml` and a handler, in the repository that owns it, not as a script beside it. They keep decision logic out of agent shims and dashboard components, give every table exactly one writer, and, when making a claim about the system, use the proof mode the claim needs rather than a mock.

## Where it is enforced

- **Uncontracted code.** The canonical-file-shape check, the `omnibase_core` node `src/omnibase_core/nodes/node_canonical_file_shape_check_compute/`, runs in `omnibase_infra` as a pre-commit hook and as the `canonical-file-shape` job of `.github/workflows/ci.yml`. It refuses a new code file outside `src/<pkg>/{nodes,handlers,models,protocols,contracts,enums}/`, the `checker_*` and `validator_*` modules of a package's `validation/` directory, `tests/` and `docs/`. Existing files are listed in the shrink-only `.onex_ratchets/canonical_file_shape_baseline.txt`, which refuses a new line, and the CI job plants a bad sample on every run and fails unless the check refuses it.
- **One owner per table.** `omnibase_infra` `src/omnibase_infra/validation/application_relation_ownership.py` checks that the node contracts and service manifests it is given, and a supplied inventory, declare exactly one owner for every database relation; readers never count as owners. Its unit tests run in the `omnibase_infra` CI.
- **Static validation.** `ValidatorNodePurity` in `omnibase_core` `src/omnibase_core/validation/validator_node_purity.py` flags network clients (`net-client`), environment access (`env-access`) and file I/O (`file-io`) in files under a `nodes` directory; see [Node Purity Guarantees](../architecture/onex-node-purity-guarantees.md). `omnibase_core` exports it as the pre-commit hook `node-purity`, which `omnimarket` runs over its compute and reducer nodes.
- **Contract validation.** `omnibase_infra` `src/omnibase_infra/validators/handler_routing_schema.py` fails a node contract whose `handler_routing.handlers[]` entry cannot be parsed into a dispatcher.
- **Replay validation.** `omnimarket` `src/omnimarket/nodes/node_delivery_replay_projection_compute/` folds an ordered event sequence into a projection checksum and terminal cursor and, when given an expected result, reports whether a replay diverged.
- **Runtime evidence.** `omnibase_infra` `scripts/ci/c28_consumer_flow_probe.py` reads consumer-flow counters from a running runtime; its exit code is the verdict, with "could not look" (exit 2) kept apart from "failed" (exit 1).
- **Mocks.** For the dashboard, [the component truth boundary](../architecture/omnidash-component-truth-boundary.md) says: "Mocks and fixtures prove component behavior only; they do not prove runtime truth."

## Example: replay proven without a cluster

`node_delivery_replay_projection_compute` is a pure COMPUTE node whose contract marks its lifecycle as experimental. Its contract says it is "Directly-invoked only (no Kafka producer/consumer)" and that "Determinism is proven in-process/in-test — no live bus/DB/cluster dependency". The replay logic lives in one contracted node with no I/O, so its claim, that the same sequence always yields the same checksum and cursor, is proven by replay validation in a test, and when the node is invoked the runtime resolves the same handler through its contract.

## What breaking it looks like

A new script dropped into `scripts/` is refused by the canonical-file-shape check. A node handler that imports an HTTP client or reads `os.environ` is flagged by the purity validator. A second node declaring ownership of an existing table fails the ownership validator. A contract in a schema the runtime cannot parse is the case `handler_routing_schema.py` exists for: it parsed to zero handlers while the topic was still consumed, so the topic looked handled and no handler ran.

## Where the code does otherwise

- The canonical-file-shape baseline in `omnibase_infra` still lists many code files outside the canonical locations, including tools named on these doctrine pages, such as `src/omnibase_infra/runtime/freshness_monitor.py`, `scripts/validation/check_migration_class.py` and `scripts/ci/c28_consumer_flow_probe.py`. The ratchet stops growth; it does not move them.
- The purity validator honours a per-line suppression, `# node-purity-ok: <reason>`. In `omnimarket` the `node-purity` hook covers compute and reducer nodes only, and an explicit list of files is excluded from it.

## Related

[Truth Must Be Proven, Not Claimed](truth-must-be-proven.md) says when a claim counts as proven; [Ingestion and Interpretation Are Separate](ingestion-and-interpretation-separate.md) draws the line inside the runtime layer; [Evidence Is a First-Class Output](evidence-is-first-class-output.md) covers what the evidence layer produces.
