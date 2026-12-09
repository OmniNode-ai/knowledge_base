---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Reducers Define State Progression"
topics: [replay-correctness]
refs: [doctrine/deterministic-under-replay.md, doctrine/canonical-reducers-win.md, doctrine/state-is-materialized-projection.md]
---

# Reducers Define State Progression

State progression is defined by the projection's reducer contract.

For last-write-wins projections:

- newer sequence or version supersedes older

For FSMs, aggregates, counters, and lifecycle projections:

- reducer semantics define valid transitions

Old or out-of-order events must be handled according to contract:

- ignored
- quarantined
- treated as no-op
- explicitly rejected

They must never silently corrupt state.

## What it means in practice

State-transition logic lives in a node with the REDUCER archetype, not in an effect node, a consumer loop or a script. A reducer returns the next state and its intents and does no I/O; an effect node carries out each intent. The contract or the handler says which of the four outcomes an old or out-of-order event gets, and a test of out-of-order handling proves it. A reducer never reads a file, a database or the environment to decide a transition.

## Where it is enforced

- **omnibase_core.** `scripts/check_node_purity.py` checks that COMPUTE and REDUCER nodes stay free of I/O, networking, subprocesses and cached state, and runs as the `node-purity-check` job of `.github/workflows/ci.yml`.
- **omnimarket.** `.pre-commit-config.yaml` runs omnibase_core's `node-purity` pre-commit hook over every `node_*_compute` and `node_*_reducer` directory.

## Current limits

- In omnibase_core and omnimarket, the purity check does not see a reducer that applies every event it receives, so the node's own out-of-order tests must catch it.
- In omnimarket, the `node-purity` hook excludes a list of grandfathered handler files.
- In omnibase_infra, the registration projector contract (`src/omnibase_infra/projectors/contracts/registration_projector.yaml`) marks its state-transition update `skip_ordering_check: true` and relies on the event pipeline, not the write, for ordering.

## Related

- [Repository Map and Runtime Concepts, Concept 2](../architecture/repository-map-and-runtime-concepts.md#concept-2--four-node-archetypes-with-enforced-output-purity)
- [Canonical Reducers Win](canonical-reducers-win.md) and [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md)
- [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md): the dispatch lifecycle as a typed FSM
- [ADR-0032: Reducer Output Exception Consistency](../adrs/ADR-0032-reducer-output-exception-consistency.md)
- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md)
