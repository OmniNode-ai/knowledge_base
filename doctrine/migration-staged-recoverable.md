---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Migration Must Be Staged and Recoverable"
topics: [migration-safety]
refs: [doctrine/evidence-is-first-class-output.md, doctrine/fail-fast-and-loud.md, doctrine/deterministic-under-replay.md]
---

# Migration Must Be Staged and Recoverable

No system is replaced without proof.

Required approach:

- parallel or shadow validation where practical
- staged rollout
- explicit deprecation
- rollback or forward-repair plan
- observable comparison between old and new paths
- durable evidence before deletion

A new system must match or exceed the correctness guarantees of the system it replaces.

## What this means in practice

A replacement runs beside what it replaces before it takes over, a change that cannot be undone says so, and the old path is removed only once a recorded comparison shows the new one is at least as correct. A developer writing a schema change splits it into an additive step that the running code can still read and a separate destructive step, and declares which is which. They do not edit a migration that has already been applied, and they do not delete a source table or a code path on the strength of a claim that the new path works.

## Where it is enforced

- In `omnibase_infra`, a destructive statement in a migration declared `expand-only` fails `scripts/validation/check_migration_class.py`, which runs as the pre-commit hook `onex-check-migration-class` and in the `node-migration-declaration-check` CI job.
- In `omnibase_infra`, the next step of the `node-migration-declaration-check` job in `.github/workflows/ci.yml` checks that applied node migrations are append-only, so an edit to an applied node migration fails.
- In `omnibase_infra`, a `forward-only` or `contract` migration is a rollback barrier that only a recorded run of the paired down-migration in `config/migration_down_executions.yaml` lifts; that file is written only by `scripts/migrations/record_down_migration_execution.py`, which records PASS only when the down step restored the earlier catalog exactly.

## Related records

- [ADR-0027](../adrs/ADR-0027-one-application-database-domain-separation.md) applies this principle to the application database: "Migration is additive-first. Source relations remain intact until transformation, cutover, and rollback evidence pass."
- [Evidence Is a First-Class Output](evidence-is-first-class-output.md) and [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md).
