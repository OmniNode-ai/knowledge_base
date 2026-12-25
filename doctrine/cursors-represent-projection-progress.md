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

## What it means in practice

A projection declares its cursor in its contract and stores it in a column its writer sets, and a reader compares a cursor value only with values from the same scope. When a writer revises a row in place, it re-stamps the cursor, so a reader that has passed the row sees it again. A developer never compares a Kafka offset across topics or partitions, and never treats a page number, a row offset or the reader's own clock as a cursor.

## Where it is enforced

- **omnibase_core.** `ModelCursorContract` (`src/omnibase_core/models/projection/model_cursor_contract.py`) types a cursor as `kafka_offset`, `timestamp` or `sequence` and records whether it supports replay.
- **omnibase_infra.** `registration_projections` stores `last_applied_offset` together with `last_applied_partition`, plus `last_applied_sequence` for transports without offsets (`docker/migrations/forward/001_registration_projection.sql`).
- **omnimarket.** `ModelReplayCursor` (`src/omnimarket/nodes/node_delivery_replay_projection_compute/models/model_replay_cursor.py`) records the highest offset seen for each `(topic, partition)`, plus an event count and a canonical token for equality and divergence checks.

## Current limits

- In omnibase_core, `ModelCursorContract` admits `cursor_type="timestamp"`, which is not a canonical sequence; [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md) allows event time only when its clock authority is defined by contract.

## Related

- [State Is a Materialized Projection](state-is-materialized-projection.md) and [Authoritative Projections Own Truth](authoritative-projections-own-truth.md)
- [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md)
- [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md)
- [ADR-0004: Registry-Owned Consumer Surface](../adrs/ADR-0004-registry-owned-consumer-surface.md): `registration_projections`, whose offset columns are described above
