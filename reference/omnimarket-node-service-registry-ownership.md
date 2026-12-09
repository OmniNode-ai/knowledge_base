---
type: reference
status: current
date: "2026-09-01"
title: "OmniMarket node_service_registry Ownership"
topics:
  - omnimarket
  - database
  - migrations
refs: []
---

# node_service_registry Migration Ownership

## Decision

`omnimarket.nodes.node_projection_registration` is the DDL owner for the
`node_service_registry` table.

`node_service_registry` is an omnimarket projection/API read model in
`omnidash_analytics`. It is not the canonical infra registration storage table.
`omnibase_infra` owns runtime registration storage and `registration_projections`;
it must not author its own `CREATE TABLE node_service_registry` migration. It runs the
omnimarket-owned migrations as a vendored copy under
`docker/migrations/forward/nodes/node_projection_registration/`, mirrored from the
omnimarket source by `scripts/sync-node-migrations.sh`; that copy also holds two grant
migrations (`0006`, `0008`) that have no counterpart in omnimarket.

## Evidence

- The live omnimarket projection node declares ownership for
  `node_service_registry` in
  `src/omnimarket/nodes/node_projection_registration/metadata.yaml`.
- The table is created by
  `src/omnimarket/nodes/node_projection_registration/migrations/0000_create_node_service_registry.sql`.
  Later numbered migrations in the same directory (`0001` to `0005` and `0007`) evolve it: heartbeat columns, row-level-security changes and projection watermarks.

## Validation

Run the focused ownership proof:

```bash
uv run pytest tests/test_node_service_registry_migration_ownership.py -q
```
