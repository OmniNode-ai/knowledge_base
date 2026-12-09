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

## What it means in practice

A reducer or pure COMPUTE handler takes everything that decides authoritative state as input: the event, the prior state, and any time or randomness it uses. It does not read the clock, a random source, a database, the network, a file or an environment variable while deciding state; that work belongs in an EFFECT node. A timestamp that matters comes from the event or from an injected clock, and events are applied in their contracted order, not in the order they arrived.

## Where it is enforced

- `omnibase_core` runs its node purity check, `scripts/check_node_purity.py`, as the `check-node-purity` pre-push hook in `.pre-commit-config.yaml` and as the `node-purity-check` job in `.github/workflows/ci.yml`.
- In `omnibase_core`, `ServiceReplaySafetyEnforcer` (`src/omnibase_core/services/replay/service_replay_safety_enforcer.py`) classifies each effect as deterministic or not, and in its default `STRICT` mode a non-deterministic effect raises `ModelOnexError` with `REPLAY_ENFORCEMENT_BLOCKED`.
- In `omnibase_core`, `tests/unit/services/replay/test_service_replay_safety_enforcer.py` pins the enforcer's behaviour.

## Current limits

- In `omnibase_core`, `scripts/check_node_purity.py` lists `datetime`, `time`, `random`, `uuid` and `secrets` among the standard-library modules a pure node may import.
- In `omnibase_core`, `ValidatorNodePurity` covers only network clients, environment access and file I/O.

## Related records

- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md) and [ADR-0009: Complexity-Aware Delegation Routing](../adrs/ADR-0009-complexity-aware-delegation-routing.md) apply this principle.
- [PIVOT-0001: Ingestion Is Not Interpretation](../pivots/PIVOT-0001-ingestion-is-not-interpretation.md) and [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md) record where it came from.
- [Node Purity Guarantees](../architecture/onex-node-purity-guarantees.md), [Pure FSM Reducer Pattern](../architecture/onex-pure-fsm-reducer-pattern.md) and [Compute Plugin Determinism](../architecture/omnibase-infra-compute-plugin-determinism.md) describe the node rules it relies on.
- [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md) is the neighbouring principle.
