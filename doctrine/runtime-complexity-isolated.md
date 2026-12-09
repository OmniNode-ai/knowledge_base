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

The hard parts of the platform, consuming the event stream, wiring handlers, building projections, checking contracts and producing evidence, live in a few owned layers, and everything around them stays thin. A developer adds a capability as a node, a `contract.yaml` and a handler, in the repository that owns it, not as a script beside it. They keep decision logic out of agent shims and dashboard components, give every table exactly one writer, and, when making a claim about the system, use the proof mode the claim needs rather than a mock.

## Where it is enforced

- The canonical-file-shape check, the `omnibase_core` node `src/omnibase_core/nodes/node_canonical_file_shape_check_compute/`, runs in `omnibase_infra` as a pre-commit hook and as the `canonical-file-shape` job of `.github/workflows/ci.yml`, and refuses a new script dropped into `scripts/`.
- `omnibase_infra` `src/omnibase_infra/validators/handler_routing_schema.py` fails a node contract whose `handler_routing.handlers[]` entry cannot be parsed into a dispatcher.
- `omnibase_infra` `scripts/ci/c28_consumer_flow_probe.py` reads consumer-flow counters from a running runtime; its exit code is the verdict, with "could not look" (exit 2) kept apart from "failed" (exit 1).

## Current limits

- In `omnibase_core`, the node purity validator honours a per-line suppression, `# node-purity-ok: <reason>` (see [Node Purity Guarantees](../architecture/onex-node-purity-guarantees.md)).

## Related

[Repository Map and Runtime Concepts](../architecture/repository-map-and-runtime-concepts.md) maps the layers to repositories. See also [Truth Must Be Proven, Not Claimed](truth-must-be-proven.md), [Ingestion and Interpretation Are Separate](ingestion-and-interpretation-separate.md), [Evidence Is a First-Class Output](evidence-is-first-class-output.md) and, for the dashboard, [the component truth boundary](../architecture/omnidash-component-truth-boundary.md).
