---
type: doctrine
status: accepted
date: "2026-05-23"
title: "State Is a Materialized Projection"
topics: [projection-authority]
refs:
  - doctrine/authoritative-projections-own-truth.md
  - doctrine/reducers-define-state-progression.md
  - doctrine/ingestion-and-interpretation-separate.md
  - adrs/ADR-0003-registration-runtime-registry-boundary.md
  - adrs/ADR-0004-registry-owned-consumer-surface.md
---

# State Is a Materialized Projection

State must be explicitly constructed from source events or contracted inputs.

A projection owns:

- sequencing
- reduction
- aggregation
- shape
- cursor semantics

There is no hidden authoritative state.

## What it means in practice

A value that is shown to a user or used to make a decision is written by a projection or reducer node, from events, into a table that node's contract declares in `db_io.db_tables` with its migration. It is read through the node contract's `projection_api` section, served at `GET /projection/{topic}` by omnimarket's projection API (`src/omnimarket/projection/api_server.py`). A developer does not keep a state file next to a tool, read another service's database directly, or have a dashboard component assemble state from several calls.

## Where it is enforced

- **omnimarket.** `src/omnimarket/projection/discovery.py` builds the projection API's topic map from node contracts only, and a request for a topic no contract exposes gets a 404 `unknown_topic`.
- **omnimarket.** `.github/workflows/projection-exposure-drift-gate.yml` runs omnibase_core's `omnibase_core.validators.projection_exposure_drift`.
- **omnibase_core.** `ModelDataBindingContract` (`src/omnibase_core/models/dashboard/model_data_binding_contract.py`) binds a UI component to a projection topic read through `/projection/{topic}`, not to a raw database.

## Related

- [Authoritative Projections Own Truth](authoritative-projections-own-truth.md) and [Ingestion and Interpretation Are Separate](ingestion-and-interpretation-separate.md)
- [Reducers Define State Progression](reducers-define-state-progression.md), [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md) and [Cursors Represent Projection Progress](cursors-represent-projection-progress.md)
- [Repository Map and Runtime Concepts, Concept 5](../architecture/repository-map-and-runtime-concepts.md#concept-5--truth-is-projected-not-queried)
- [ADR-0004: Registry-Owned Consumer Surface](../adrs/ADR-0004-registry-owned-consumer-surface.md), which names `registration_projections` as the canonical registry truth surface, and [ADR-0003](../adrs/ADR-0003-registration-runtime-registry-boundary.md), which draws the line between the registration runtime and the registry
- [Dashboard Component Truth Boundary](../architecture/omnidash-component-truth-boundary.md) and [OmniMarket Projection API Materialization](../architecture/omnimarket-projection-api-materialization.md)
- [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md)
