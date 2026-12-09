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

## What this means in practice

A reducer is a pure fold: given the current state and one event, it returns the next state and its intents. It does no I/O. A side effect is written as an intent, and an effect node carries it out. For every event the reducer decides whether it is a valid transition from the current state. If it is not, the reducer handles it the one way its contract names, and a test proves that.

A developer therefore:

- puts state-transition logic in a node with the REDUCER archetype, not in an effect node, a consumer loop or a script;
- writes down, in the contract description or the handler, which of the four outcomes an old or out-of-order event gets;
- never lets a reducer read a file, a database or the environment to decide a transition.

## Where it is enforced

- **The REDUCER archetype.** The [repository map, Concept 2](../architecture/repository-map-and-runtime-concepts.md#concept-2--four-node-archetypes-with-enforced-output-purity), lists the four archetypes. In omnibase_core's `ModelHandlerOutput`, a REDUCER is the one archetype of the four that may return projections; its validator refuses them from the other three.
- **Purity, in omnibase_core.** `scripts/check_node_purity.py` checks that COMPUTE and REDUCER nodes stay free of I/O, networking, subprocesses and cached state. It runs as the `node-purity-check` job of omnibase_core's `.github/workflows/ci.yml`. The shared validator, `ValidatorNodePurity` in `src/omnibase_core/validation/validator_node_purity.py`, applies the rules `net-client`, `env-access` and `file-io`. omnimarket runs it as the `node-purity` pre-commit hook over every `node_*_compute` and `node_*_reducer` directory.
- **The reducer models, in omnibase_core.** `src/omnibase_core/models/reducer/` holds `ModelReducerInput`, `ModelReducerOutput` (frozen; `result` is the new state, `intents` the side effects) and `ModelIntent`.

## Example: two contracts, two choices

omnimarket's `node_loop_state_reducer` treats an out-of-order event as a no-op. Its handler, `handlers/handler_loop_state.py`, checks the event against the current phase and returns the state unchanged with no intents:

```python
if event.source_phase != state.phase:
    logger.warning(
        "Rejecting out-of-order event: source_phase=%s but current phase=%s", ...
    )
    return state, []
```

omnimarket's `node_consumer_group_state_reducer` explicitly rejects one. Its contract says that an empty census, a census for another bus lane and an out-of-order census "are refused with a typed error". Its handler raises `GroupStateTransitionError` with "the census is out of order" when `event.observed_at < prior.updated_at`.

omnibase_infra also ignores a stale heartbeat in SQL. `src/omnibase_infra/runtime/intent_effects/intent_effect_postgres_update.py` adds `last_heartbeat_at IS NULL OR last_heartbeat_at < $n` to the update, so an older heartbeat updates zero rows.

## What breaking it looks like

A reducer that applies every event it receives regresses state when an older event arrives late. A reducer that reads a file or calls a client to decide is no longer reproducible from its inputs. The purity check catches the second case: omnibase_core runs it as a CI job, and omnimarket runs it only as a commit-time hook. The purity check does not see the first case. What catches it is the node's own tests of out-of-order handling, so write one for every reducer.

## Where the code does otherwise

- omnimarket's `node-purity` hook excludes a list of grandfathered handler files. The list includes the handlers of the reducers `node_delegation_routing_reducer` and `node_navigation_history_reducer`. Single lines in other reducers are exempted with a `# node-purity-ok` comment.
- omnibase_infra's registration projector contract (`src/omnibase_infra/projectors/contracts/registration_projector.yaml`) marks its state-transition update `skip_ordering_check: true`. It relies on the event pipeline, not the write, for ordering.

## Related

- [Canonical Reducers Win](canonical-reducers-win.md) and [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md)
- [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md)
- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md): the dispatch lifecycle as a typed FSM
- [ADR-0032: Reducer Output Exception Consistency](../adrs/ADR-0032-reducer-output-exception-consistency.md)
- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md)
