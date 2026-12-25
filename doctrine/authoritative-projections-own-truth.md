---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Authoritative Projections Own Truth"
topics: [projection-authority]
refs:
  - doctrine/state-is-materialized-projection.md
  - doctrine/cursors-represent-projection-progress.md
  - doctrine/truth-must-be-proven.md
  - adrs/ADR-0003-registration-runtime-registry-boundary.md
  - adrs/ADR-0004-registry-owned-consumer-surface.md
---

# Authoritative Projections Own Truth

Truth is owned by:

- the event log
- contracted inputs
- materialized projections

Clients must:

- request authoritative data (the dashboard polls on a contract-declared interval, 120 seconds by default)
- render data
- invalidate and refetch from approved surfaces

Clients must not:

- infer authoritative system state
- merge event streams into truth
- deduplicate authoritative records
- read backend databases directly
- fabricate consistency

The dashboard must consume projection or API surfaces only: it reads projection snapshots over HTTP from the projection API and never queries a database. A standalone install may read a local file or SQLite store.

Client-side state is allowed strictly for presentation, not truth.

## Corollary: table-per-projection-handler ownership

Each projection handler exclusively owns the table(s) it writes. Other components may read those tables but never write to them. When a shared table is written by more than one handler, schema drift between the write paths produces silent inconsistency — a field written as one name by one path and queried under a different assumption by another looks like a bug in the reader, not a boundary violation. Scoping write ownership to a single handler per table means a schema change requires coordination only between that handler and its readers, not an unbounded set of writers.

## Corollary: a client never substitutes placeholder data for an empty projection

When the authoritative surface returns nothing, the client shows an empty or "no data yet" state and says why. Fixture data is for component stories and the zero-infrastructure `file` mode only; it proves component behaviour, not system truth (see [omnidash component truth boundary](../architecture/omnidash-component-truth-boundary.md)).
