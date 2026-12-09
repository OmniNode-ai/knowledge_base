---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Cursors Represent Projection Progress"
topics: [projection-authority]
refs: [doctrine/authoritative-projections-own-truth.md, doctrine/state-is-materialized-projection.md, doctrine/contracts-define-reality.md]
---

# Cursors Represent Projection Progress

A cursor is not pagination.

A cursor represents the maximum known truth boundary for a projection.

A cursor must be:

- monotonic
- projection-scoped
- comparable within its scope
- derived from canonical sequence or projection progress

Ambiguous or inconsistent cursors are invalid.

## What this means in practice

A reader asking "what have I already seen of this projection?" gets back a value the projection itself assigned as it advanced. That value is a Kafka offset, a sequence, or a counter stamped when a row is written. The reader compares it only with other values from the same scope. A page number, a row offset and the reader's own clock are not cursors.

A developer therefore:

- declares the projection's cursor in its contract, and stores it in a column the writer sets;
- re-stamps the cursor when a row is revised, so a reader that has passed the row sees it again;
- never compares a Kafka offset across topics or partitions, and never orders by a value the cursor contract does not name.

## Where it is enforced

- **The cursor contract, in omnibase_core.** `ModelCursorContract` (`src/omnibase_core/models/projection/model_cursor_contract.py`) has `cursor_type: Literal["kafka_offset", "timestamp", "sequence"]` and `supports_replay: bool`. `ModelProjectionContract.cursor` is a required field, so no `ModelProjectionContract` can omit it. omnimarket's `projection_api` exposures do not use that model. Their `cursor_column` is optional in the model, but omnimarket's CI runs a cursor-declared gate (`runtime_projection_contract_check --rule cursor`) that fails when an exposure without one is added outside a shrink-only baseline. Every projection registered in omnibase_infra's `src/omnibase_infra/models/projection/projection_contract_registry.py` uses `kafka_offset` with `supports_replay=True`.
- **Scope, in omnibase_infra.** A Kafka offset is comparable only within one topic and partition. `registration_projections` stores `last_applied_offset` together with `last_applied_partition`, plus `last_applied_sequence` for transports without offsets (`docker/migrations/forward/001_registration_projection.sql`). `ModelSequenceInfo.is_stale_compared_to` (`src/omnibase_infra/models/projection/model_sequence_info.py`) compares sequence numbers first and uses offsets as a tiebreaker only when the partitions match. The event ledger is unique on `(topic, partition, kafka_offset)` (`src/omnibase_infra/nodes/node_ledger_write_effect/contract.yaml`).
- **Replay, in omnimarket.** `ModelReplayCursor` (`src/omnimarket/nodes/node_delivery_replay_projection_compute/models/model_replay_cursor.py`) records, for each `(topic, partition)`, the highest offset seen, plus an event count and a canonical token for equality and divergence checks.
- **The projection API, in omnimarket.** On `GET /projection/{topic}`, a bus-backed exposure that declares a `cursor_column` can be read with `since`. `src/omnimarket/projection/table_reader.py` turns that into `cursor_column > since`, and the response carries a `next_cursor`. A bus-backed exposure that declares none refuses `since` with a 422 `unsupported_filter`. An exposure that is not bus-backed answers every read on that route with a 503 `not_yet_bus_backed`.

## Example

Most omnimarket exposures that declare a `cursor_column` name `projection_cursor`. In most of those tables it is a `BIGSERIAL` column the database assigns on insert; `node_evidence_dashboard_reducer` stores it as text taken from the event. Some writers that revise rows in place re-stamp the column from its sequence. In `node_projection_usage_by_model_day`, `handlers/handler_usage_by_model_day_writer.py` does this:

```sql
UPDATE public.usage_by_model_day AS agg
SET call_share = ...,
    updated_at = clock_timestamp(),
    projection_cursor = nextval('public.usage_by_model_day_projection_cursor_seq')
```

A reader walking that exposure by `since` therefore sees the revised rows again. The cursor tracks the projection's progress, not the row's identity.

## Not the same word: paging and driver cursors

Elsewhere, "cursor" names other things. The projection API's `since` parameter (named `cursor` on its evidence-pipeline routes) and its `next_cursor` response field are a keyset walk, and they are a progress cursor only when the `cursor_column` is a monotonic progress value such as `projection_cursor`. Some exposures walk by an identifier: `node_projection_done_items` uses `ticket`, `node_projection_lane_work` uses `workflow_id`, and `node_projection_automation_liveness` uses `process_key`, `run_key` and `episode_id`. Those are paging keys, not truth boundaries. Database driver cursors are unrelated too, such as the one omnibase_infra wraps in `HandlerProjectionWriteCursor` (`src/omnibase_infra/handlers/handler_projection_write_cursor.py`).

## Where the code does otherwise

`ModelCursorContract` admits `cursor_type="timestamp"`. A timestamp is not a canonical sequence, and [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md) says event time may be used only when its clock authority is defined by contract. A projection that chooses `timestamp` should name that authority in its contract.

Not every writer that revises a row in place re-stamps its cursor. The writer of `node_projection_topic_activity` updates a topic's row on conflict and leaves `projection_cursor` at the value assigned on insert, so a `since` walk that has passed that row does not return the revision.

## Related

- [State Is a Materialized Projection](state-is-materialized-projection.md) and [Authoritative Projections Own Truth](authoritative-projections-own-truth.md)
- [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md)
- [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md)
- [ADR-0004: Registry-Owned Consumer Surface](../adrs/ADR-0004-registry-owned-consumer-surface.md): `registration_projections`, whose offset columns are described above
