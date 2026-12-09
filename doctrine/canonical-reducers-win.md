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

## What this means in practice

When a projection writer updates a row in place, it must say which value orders two events for the same key, and what happens when the older one arrives second. A plain SQL upsert, `ON CONFLICT (...) DO UPDATE SET col = EXCLUDED.col` with no condition, is "whatever arrived last wins". That is exactly the accidental behaviour this rule forbids, unless the contract chooses it on purpose.

A developer therefore:

- names the ordering value in the node contract and puts the same comparison in the writer's SQL;
- declares whether a projection key can be revised by a later event (`mutable`) or is owned by one event forever (`immutable`);
- never sorts in a reader or a dashboard component to repair an order the projection did not define.

## Where it is enforced

- **Key grain, in omnimarket.** A `projection_api` exposure declares `key_grain: immutable | mutable` (`src/omnimarket/projection/models.py`). The model leaves the field optional so contracts still load; the validator `src/omnimarket/validators/key_grain_declared.py` refuses an undeclared grain, refuses a mutable-grain writer that publishes a constant `source_offset`, and refuses an `immutable` claim that the exposure's own tests do not back. Its docstring names the defect it exists for: the case "that silently produces first-writer-wins for the life of a key, with no error, no raised exception and no lag". It runs as the `key-grain-declared` job of `.github/workflows/contract-topic-closure.yml`.
- **Ordering authority for readers, in omnibase_core.** `ModelDataBindingContract` (`src/omnibase_core/models/dashboard/model_data_binding_contract.py`) requires `ordering_authority_field`, the column the upstream projection orders by, "so the client never invents an order".
- **Ordering contracts for tables, in omnibase_infra.** `ModelProjectionOrderingContract` (`src/omnibase_infra/models/projection/model_projection_ordering_contract.py`) declares a primary order field, a tie-breaker and the fields that are *not* authoritative. Its registered instance orders `dispatch_eval_results` by `evaluated_at` descending, breaks ties on `dispatch_id`, and marks `created_at` non-authoritative. `tests/unit/db/test_dispatch_eval_results_migration.py` pins all of it. Nothing outside tests reads this contract, so it records the order rather than applying it.

## Example

omnimarket's `node_projection_ci_attempt_outcome` declares in its contract a composite `dedupe_key` and `ordering_key: observed_at`, a producer-assigned time and never an ingest clock. The writer, `handlers/handler_ci_attempt_outcome_writer.py`, applies it in the conflict arm:

```sql
ON CONFLICT (repository, pr_number, head_sha, check_name, run_attempt)
DO UPDATE SET ...
WHERE {TABLE_CI_ATTEMPT_OUTCOME}.observed_at < EXCLUDED.observed_at
```

A redelivered older event matches the key, fails the `WHERE`, and leaves the newer row as it is.

## What breaking it looks like

An unconditioned upsert on a mutable row lets a redelivered or late event overwrite a newer one, and nothing reports it. A writer on a mutable key that stamps every revision with the same `source_offset` makes each revision look no newer than the first, so the first write wins for good. The key-grain gate catches the second case. The first is caught only by the writer's own tests. For the ci-attempt-outcome writer, a test against a real Postgres checks that an older redelivery does not overwrite a newer row.

## Where the code does otherwise

- `ModelProjectionContract.ordering_contract_ref` is optional, with a default of `None`, in both omnibase_core and omnibase_infra. Every projection registered in omnibase_infra's `src/omnibase_infra/models/projection/projection_contract_registry.py` (contract registry, topic registry, registration) leaves it `None`. For those projections, declaring the ordering rule is a convention: no model check enforces it.
- omnibase_infra's generic projector upsert (`src/omnibase_infra/runtime/mixins/mixin_projector_sql_operations.py`) builds `ON CONFLICT (...) DO UPDATE SET` with no ordering condition. A projection that relies on it gets arrival order unless its own writer adds a guard.

## Related

- [Reducers Define State Progression](reducers-define-state-progression.md) and [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md)
- [ADR-0005: Dispatch Lifecycle Canonical Source](../adrs/ADR-0005-dispatch-lifecycle-canonical.md): typed lifecycle events are canonical, and the YAML record is a projection of them
- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md)
- [OmniMarket Projection API Materialization](../architecture/omnimarket-projection-api-materialization.md)
