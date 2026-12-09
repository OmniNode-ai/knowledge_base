---
type: architecture
status: accepted
date: "2026-09-01"
title: "OmniMarket Projection API Materialization"
topics:
  - omnimarket
  - projection
  - database
refs: []
---

<!-- Migrated from omnimarket:docs/migrations/projection-api-materialization.md on 2026-09-01 -->

# Projection API Materialization

`projection_api.expose: true` only exposes a contract-declared topic through
the projection API. It does not create the backing table or view.

Every exposed projection topic needs a separate materialization authority:

- a node-owned migration that creates the exposed table or view;
- or `db_io.db_tables`/`metadata.yaml` ownership that declares the DDL owner
  and migration path, backed by node-local cold DDL proof.

The accepted authority sources are `metadata.yaml` `ownership.<table>` with
`ddl_owner` and `create_migration`; a `db_io.db_tables` entry with a `migration`
and an `access` of `write`, `read_write` or `owner`; or a node-local
`migrations/*.sql` file that creates the relation.

The projection validation ratchet lives in `omnimarket.projection.validation` and checks
the contract name, topic, table/view, declared materialization authority, and
cold migration proof. Missing authority is a contract error; missing table/view
DDL is a cold-runtime readiness error before a dashboard can treat the surface
as projection-backed.

## DB target

Each table a projection node writes is declared in the node's `contract.yaml`
under `db_io.db_tables`, with a `database_ref` (a logical database resolved by
the deployment topology; `application` for the dashboard-facing projection
tables), a `schema`, the node-local `migration` that creates the table, an
`access` mode and a `role`. Choose the `database_ref` by which service reads the
table: the projection API reader and the writer must resolve the same database.
Do not assume a single materialization target.

`node_projection_session_outcome`, `node_projection_baselines`,
`node_projection_routing_decision`, `node_projection_pattern_learning` and
`node_projection_cost_by_repo` all declare `database_ref: application`.
`node_log_projection` declares no `db_io`: it is a reducer that publishes a
snapshot topic.

A past attempt to repoint `node_projection_routing_decision` to a different
database was retracted, because it split the writer from the reader. The table
now lives in the same projection database as its sibling projection tables.
