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

## What the words mean

A **projection** is a read model: a table or view written by a node that folds events from the bus. Its node contract declares the projection, and the projection can be rebuilt from those events. **Hidden authoritative state** is any value that something acts on but that no projection holds. Examples are a JSON file on one host, a module-level list in a running process, a hand-maintained table, or a service's in-memory answer.

## What this means in practice

If a value is shown to a user or used to make a decision, a developer:

- writes it with a projection or reducer node, from events, into a table that node's contract declares (`db_io.db_tables`, with its migration);
- exposes it for reading through the node contract's `projection_api` section, read at `GET /projection/{topic}` in omnimarket's projection API (`src/omnimarket/projection/api_server.py`);
- makes the projection own its ordering and cursor columns, as [Reducers Define State Progression](reducers-define-state-progression.md), [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md) and [Cursors Represent Projection Progress](cursors-represent-projection-progress.md) describe.

A developer does not keep a state file next to a tool, read another service's database directly, or have a dashboard component assemble state from several calls.

## Where it is enforced

- **Contract discovery, in omnimarket.** `src/omnimarket/projection/discovery.py` builds the projection API's topic map from node contracts only. A request for a topic no contract exposes gets a 404 `unknown_topic` (`src/omnimarket/projection/read_page.py`).
- **Materialization, in omnimarket.** `src/omnimarket/projection/validation.py` checks that an exposed topic has a declared materialization authority and a node-local migration that creates its table or view. A unit test (`tests/unit/projection/test_projection_materialization_validation.py`) runs it over the exposures of a named set of contracts. At read time, a missing table is a typed error that the API turns into an explicit `503`, never an empty `200`. The rules are in [OmniMarket Projection API Materialization](../architecture/omnimarket-projection-api-materialization.md).
- **Column drift, in omnimarket CI.** `.github/workflows/projection-exposure-drift-gate.yml` runs omnibase_core's `omnibase_core.validators.projection_exposure_drift`. For an exposure whose table or view the node's own migrations create, it fails when the exposure names a column those migrations do not create.
- **Readers, in omnibase_core.** `ModelDataBindingContract` (`src/omnibase_core/models/dashboard/model_data_binding_contract.py`) binds a UI component to a projection topic read through `/projection/{topic}`, "no raw DB". The dashboard side is described in [Dashboard Component Truth Boundary](../architecture/omnidash-component-truth-boundary.md).
- **Runtime contracts, in omnibase_infra.** `src/omnibase_infra/models/projection/projection_contract_registry.py` declares, as a `ModelProjectionContract`, the source topics, freshness SLA, cursor and degraded behaviour of the projections it registers: the contract registry, the topic registry and registration.

## Example

omnimarket's `node_consumer_group_state_reducer` replaced a hidden file with a projection. Its contract says: "Pure fold, no I/O, no file: this replaces the empty_since.json the guard's old reaper kept." The record also carries a decision digest that the reap effect recomputes, so "a reap decided anywhere else (a file, a hand-built list) is refused there."

The node registry follows the same rule. [ADR-0004](../adrs/ADR-0004-registry-owned-consumer-surface.md) names `registration_projections` as the canonical registry truth surface, and [ADR-0003](../adrs/ADR-0003-registration-runtime-registry-boundary.md) draws the line between the registration runtime and the registry.

## What breaking it looks like

A reducer or compute node that writes a file or opens a database client fails the node-purity check (see [Reducers Define State Progression](reducers-define-state-progression.md)). An exposure with no table behind it is refused with a `503` instead of serving an empty page. A column name that drifts from the migration fails the drift gate. None of those three checks looks at state held inside an effect node or a service.

## Where the code does otherwise

`ModelProjectionContract` exists twice: in omnibase_core (`src/omnibase_core/models/projection/model_projection_contract.py`) and in omnibase_infra (`src/omnibase_infra/models/projection/model_projection_contract.py`), and omnibase_infra holds its own `ModelCursorContract` too. The infra registry uses its own `ModelProjectionContract`, which it describes as "local until the published omnibase_core package contains the projection contract modules."

The materialization check runs in tests over a named set of contracts, not over every exposure. `validate_topic_map_tables` in the same module, which marks an exposure `DEGRADED` when its table is missing, has no caller in omnimarket's source, so the projection API's startup does not run it.

## Related

- [Authoritative Projections Own Truth](authoritative-projections-own-truth.md) and [Ingestion and Interpretation Are Separate](ingestion-and-interpretation-separate.md)
- [Repository Map and Runtime Concepts, Concept 5](../architecture/repository-map-and-runtime-concepts.md#concept-5--truth-is-projected-not-queried)
- [PIVOT-0005: Event Streams Are Not Authoritative State](../pivots/PIVOT-0005-event-streams-are-not-authoritative-state.md)
