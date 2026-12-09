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

## What this means in practice

- A projection that serves ordered rows names the field that orders them and a tie-breaker, and readers sort by those fields, not by insertion order or by a write timestamp such as `created_at`.
- A projection that applies updates records the position of the last event it applied and refuses an event that is older than that position, so a late delivery cannot overwrite newer state.
- A Kafka offset orders events only within one partition of one topic. Comparing positions across topics or partitions needs a shared authority that assigns comparable values.
- An event time is the time the producer recorded. A consumer does not stamp one with its own clock, and does not guess an offset for a timestamp that has none.

No field named `event_time_ms` exists in the platform code today; the event-time rule above applies to whichever event-time field a projection uses, such as the envelope's `envelope_timestamp`.

## Where it is enforced today

- **The ordering contract.** `omnibase_infra` declares `ModelProjectionOrderingContract` in `src/omnibase_infra/models/projection/model_projection_ordering_contract.py`, with `projection_table`, `primary_order_field`, `tie_breaker_field`, `direction` and `non_authoritative_fields`. The registered instance, for the `dispatch_eval_results` table, is:

  ```python
  DISPATCH_EVAL_RESULTS_ORDERING_CONTRACT = ModelProjectionOrderingContract(
      projection_table="dispatch_eval_results",
      primary_order_field="evaluated_at",
      tie_breaker_field="dispatch_id",
      direction=EnumProjectionOrderingDirection.DESCENDING,
      non_authoritative_fields=("created_at",),
  )
  ```

  `test_dispatch_eval_results_projection_ordering_contract_registered` in `tests/unit/db/test_dispatch_eval_results_migration.py` pins each field, and the same file checks that the table's migration creates the `evaluated_at desc` index.
- **The cursor contract.** Every `ModelProjectionContract` (`src/omnibase_infra/models/projection/model_projection_contract.py`) must carry a `cursor`, a `ModelCursorContract` whose `cursor_type` is one of `kafka_offset`, `timestamp` or `sequence`.
- **Position fields and a staleness comparison.** `ModelRegistrationProjection` stores `last_applied_event_id`, `last_applied_offset`, `last_applied_sequence` and `last_applied_partition`; `src/omnibase_infra/projectors/contracts/registration_projector.yaml` maps them from the envelope's message id, `offset`, `sequence_number` and `partition`. `ModelSequenceInfo.is_stale_compared_to` (`src/omnibase_infra/models/projection/model_sequence_info.py`) treats a lower sequence as stale and, for the same sequence in the same partition, a lower offset as stale, and `ModelRegistrationProjection.is_stale` calls it. `tests/unit/models/projection/test_model_sequence_info.py` pins those cases.
- **Clock authority for event time.** The runtime's `_extract_projection_envelope_timestamp` in `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` passes on the producer's `envelope_timestamp` only when it is a timezone-aware `datetime`. Otherwise it returns `None`: "never `now()`, never an invented time".

## What breaking it looks like

A reader that orders by `created_at` shows rows in the order they were written, which changes on replay. A projector that applies whatever arrives last lets a redelivered older event regress state. The ordering-contract tests fail if the declared fields change, and the sequence tests fail if the stale comparison changes. Nothing fails if a projection declares no ordering at all (below).

## Where the code does otherwise

- "Every projection must declare its ordering contract" is not enforced. `ordering_contract_ref` on `ModelProjectionContract` is optional and defaults to `None`, and the projections registered in `projection_contract_registry.py` (`contract_registry`, `topic_registry` and `registration`) all set it to `None`. All use a `kafka_offset` cursor.
- The registered ordering contract orders by a timestamp, `evaluated_at`, with `dispatch_id` as tie-breaker, not by an ingest-assigned sequence, and `ModelProjectionOrderingContract` has no field that names whose clock sets it. `ModelCursorContract` also admits a `timestamp` cursor.
- In `registration_projector.yaml`, the `state_transition` partial update is described as "a simplified upsert WITHOUT sequence ordering checks" and carries `skip_ordering_check: true`; it relies on the event-processing pipeline for order.
- In `omnibase_infra`'s `src`, `ModelRegistrationProjection.is_stale` has no caller outside its own docstring examples, and no code compares an incoming event's offset or sequence with the stored one before writing a registration row. `registration_projector.yaml` refers to a `projector_registration.py` that is not in the repository.

## Related records

- [PIVOT-0004: Reducers Own State Progression](../pivots/PIVOT-0004-reducers-own-state-progression.md) and [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md) record where this principle came from.
- [Technical Design: OmniNode Platform Architecture](../architecture/omninode-architecture-technical-design.md) applies it.
- [Cursors Represent Projection Progress](cursors-represent-projection-progress.md) and [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md) are the neighbouring principles.
