---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Ordering Must Be Explicit and Contracted"
topics: [replay-correctness]
refs: [doctrine/deterministic-under-replay.md, doctrine/contracts-define-reality.md]
---

# Ordering Must Be Explicit and Contracted

Every projection must declare its ordering contract.

Canonical ordering must be based on:

- ingest-assigned sequence
- projection version
- another explicitly contracted monotonic value

`event_time_ms`:

- may be used only when its clock authority is explicitly defined by contract
- must not be assumed globally reliable

No component may rely on incidental arrival order.

Cross-source global ordering is valid only when a shared ingest ledger, or equivalent authority, assigns comparable sequence values.

## What it means in practice

A projection that serves ordered rows names the field that orders them and a tie-breaker, and readers sort by those fields, not by insertion order or by a write timestamp. A projection that applies updates records the position of the last event it applied and refuses an older one, so a late delivery cannot overwrite newer state. A Kafka offset orders events only within one partition of one topic, and an event time is the time the producer recorded, never one a consumer stamps with its own clock.

## Where it is enforced

- `omnibase_infra` declares `ModelProjectionOrderingContract` in `src/omnibase_infra/models/projection/model_projection_ordering_contract.py`, with `projection_table`, `primary_order_field`, `tie_breaker_field`, `direction` and `non_authoritative_fields`.
- In `omnibase_infra`, `test_dispatch_eval_results_projection_ordering_contract_registered` in `tests/unit/db/test_dispatch_eval_results_migration.py` pins each field, and the same file checks that the table's migration creates the `evaluated_at desc` index.
- In `omnibase_infra`, every `ModelProjectionContract` (`src/omnibase_infra/models/projection/model_projection_contract.py`) must carry a `cursor`, a `ModelCursorContract` whose `cursor_type` is one of `kafka_offset`, `timestamp` or `sequence`.

## Current limits

- In `omnibase_infra`, "every projection must declare its ordering contract" is not enforced.
- In `omnibase_infra`, the `state_transition` partial update in `src/omnibase_infra/projectors/contracts/registration_projector.yaml` is described as "a simplified upsert WITHOUT sequence ordering checks" and carries `skip_ordering_check: true`; it relies on the event-processing pipeline for order.

## Related records

- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md) and [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md) record where this principle came from.
- [Technical Design: OmniNode Platform Architecture](../architecture/omninode-architecture-technical-design.md) applies it.
- [Cursors Represent Projection Progress](cursors-represent-projection-progress.md) and [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md) are the neighbouring principles.
