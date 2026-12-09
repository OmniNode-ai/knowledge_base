---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Systems Must Be Deterministic Under Replay"
topics: [replay-correctness]
refs:
  - doctrine/ordering-must-be-explicit.md
  - doctrine/reducers-define-state-progression.md
  - doctrine/canonical-reducers-win.md
  - adrs/ADR-0005-dispatch-lifecycle-canonical.md
---

# Systems Must Be Deterministic Under Replay

A valid system guarantees:

```text
same canonical input sequence
+ same contract / reducer version
-> same projected state
```

Replay must not depend on:

- wall-clock timing
- consumer arrival order
- process restarts
- transient runtime state

If replay produces different authoritative state, the system is incorrect.

## What this means in practice

Anything that decides authoritative state takes everything it needs as input: the event, the prior state, and any time or randomness it uses, handed in rather than read from the machine. A developer writing a reducer or a pure COMPUTE handler:

- does not call `datetime.now()`, `random` or `uuid4()` to decide what the state becomes; a timestamp that matters comes from the event or from an injected clock;
- does not read a database, the network, a file or an environment variable in the middle of a reduction; that work belongs in an EFFECT node;
- applies events in the order the projection's ordering contract names, not in the order they happened to arrive (see [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md)).

## Where it is enforced today

- **Purity of pure nodes.** `omnibase_core` runs `scripts/check_node_purity.py` as the `check-node-purity` pre-push hook in `.pre-commit-config.yaml` and as the `node-purity-check` job in `.github/workflows/ci.yml`. It reads only the `node_*.py` files directly under `src/omnibase_core/nodes/` and `src/omnibase_core/infrastructure/`, which hold the node base classes, not the node packages in subdirectories, and exits 1 when a COMPUTE or REDUCER class there imports a networking or database client, writes to the filesystem, or imports subprocess or threading modules. `ValidatorNodePurity` (`src/omnibase_core/validation/validator_node_purity.py`) applies the rules `net-client`, `env-access` and `file-io` to files under a `nodes` directory; `omnibase_core` publishes it as the `node-purity` hook, which `omnimarket`, `omniintelligence` and `omnimemory` run over their node code.
- **Replay seams.** `omnibase_core` provides `ServiceTimeInjector` (a `fixed_time` makes every time query return that time), `ServiceRNGInjector` (a seeded generator) and `InjectorUUID` under `src/omnibase_core/services/replay/`, and `ModelReplayContext` (`src/omnibase_core/models/replay/model_replay_context.py`) bundles the frozen time, RNG seed and effect records a replay needs. Core's node mixins, such as `mixins/mixin_node_executor.py` and `mixins/mixin_node_lifecycle.py`, take the timestamps of their log records, and in the lifecycle mixin of the node-announce event, from a module-level `ServiceTimeInjector()` that has no fixed time, so those timestamps are the current time.
- **Replay safety.** `ServiceReplaySafetyEnforcer` (`src/omnibase_core/services/replay/service_replay_safety_enforcer.py`) classifies each effect as deterministic or not. Its default mode is `STRICT`, in which a non-deterministic effect raises `ModelOnexError` with `REPLAY_ENFORCEMENT_BLOCKED`; the other modes are `WARN`, `PERMISSIVE` and `MOCKED`. Its behaviour is pinned by `tests/unit/services/replay/test_service_replay_safety_enforcer.py`.

## An example: replaying a delivery sequence

`omnimarket`'s `node_delivery_replay_projection_compute` is a pure COMPUTE node that folds an ordered event sequence into two signals and, given an expected result, reports whether the replay diverged:

- `projection_checksum`, a sha256 hash chain over the events plus a last-write-wins view, which changes with content and with order;
- a `ModelReplayCursor`, the highest offset per topic and partition plus the event count, which changes when an event is dropped or added, or when a partition's highest offset changes, but not when events are reordered.

Its handler (`handlers/handler_delivery_replay_projection.py`) states the property directly: "No I/O, no clock, no randomness." The tests in `tests/unit/nodes/node_delivery_replay_projection_compute/` include `test_repeated_calls_identical_projection` and `test_reorder_changes_checksum_but_not_cursor`.

## What breaking it looks like

A reducer that writes `datetime.now()` into a state column, or reads a row from the database to decide a transition, produces different state each time the same events are replayed. An import of a client the `node-purity` hook lists, such as `httpx` or `asyncpg`, in a node file that the hook covers fails that hook. When an expected result is supplied, a replay of the same sequence that yields a different `projection_checksum` is reported as `diverged`.

## Where the code does not yet hold the line

- The two node purity checks above do not catch clock or randomness reads. `check_node_purity.py` lists `datetime`, `time`, `random`, `uuid` and `secrets` among the standard-library modules a pure node may import, and `ValidatorNodePurity` covers only network clients, environment access and file I/O. A call such as `datetime.now(UTC)` inside a reducer passes both. In `omnibase_infra`, a test does catch it: `tests/unit/nodes/reducers/test_reducer_purity.py` fails a `*_reducer.py` or `reducer.py` file under `src/omnibase_infra/nodes/` that calls `datetime.now()` or `datetime.utcnow()` on a line not marked as an exception.
- The delivery replay node is marked `lifecycle: experimental` and is invoked directly; its contract declares no bus producer or consumer and says determinism "is proven in-process/in-test".

## Related records

- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md) and [ADR-0009: Complexity-Aware Delegation Routing](../adrs/ADR-0009-complexity-aware-delegation-routing.md) apply this principle.
- [PIVOT-0001: Ingestion Is Not Interpretation](../pivots/PIVOT-0001-ingestion-is-not-interpretation.md) and [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md) record where it came from.
- [Node Purity Guarantees](../architecture/onex-node-purity-guarantees.md), [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md) and [Compute Plugin Determinism](../architecture/omnibase-infra-compute-plugin-determinism.md) describe the node rules it relies on.
