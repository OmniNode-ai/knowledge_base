---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Canonical Reducers Win"
topics: [replay-correctness]
refs: [doctrine/reducers-define-state-progression.md, doctrine/ordering-must-be-explicit.md, doctrine/deterministic-under-replay.md]
---

# Canonical Reducers Win

"Latest wins" is valid only when the projection contract explicitly defines last-write-wins behavior.

Otherwise:

- reducer semantics determine truth

The system must never allow:

- first write wins by accident
- arrival order to determine truth
- UI sort order to determine truth
- undefined conflict behavior

If ordering or reducer semantics are ambiguous, the system is invalid.

## What it means in practice

When a projection updates a row in place, its contract names the value that orders two events for the same key, and the writer applies that comparison when the older event arrives second. A developer declares whether a key can be revised by a later event or is owned by one event. A developer never sorts in a reader or a dashboard component to repair an order the projection did not define. An upsert with no condition on its conflict arm lets whatever arrived last win, which is valid only where the contract chooses last-write-wins.

## Where it is enforced

- **omnimarket.** The validator `src/omnimarket/validators/key_grain_declared.py` runs as the `key-grain-declared` job of `.github/workflows/contract-topic-closure.yml`, and exists for the case that silently produces first-writer-wins for the life of a key.
- **omnibase_core.** `ModelDataBindingContract` (`src/omnibase_core/models/dashboard/model_data_binding_contract.py`) requires `ordering_authority_field`, the column the upstream projection orders by, so that a client never invents an order.

## Current limits

- In omnibase_core and omnibase_infra, `ModelProjectionContract.ordering_contract_ref` is optional with a default of `None`, and no model check requires it.
- In omnibase_infra, the generic projector upsert in `src/omnibase_infra/runtime/mixins/mixin_projector_sql_operations.py` puts no ordering condition on its conflict arm, so a projection that relies on it gets arrival order unless its own writer adds a guard.

## Related

- [Reducers Define State Progression](reducers-define-state-progression.md) and [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md)
- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md): typed lifecycle events are canonical, and the YAML record is a projection of them
- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md)
