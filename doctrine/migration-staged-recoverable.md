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

A replacement runs beside what it replaces before it takes over, a change that cannot be undone says so, and the old path is removed only once a recorded comparison shows the new one is at least as correct.

A developer writing a schema change splits it into an additive step that the running code can still read and a separate destructive step, and declares which is which. A developer bringing in a new decision policy runs it in shadow first, logging what it would have decided next to what the live path did. They do not edit a migration that has already been applied, and they do not delete a source table or a code path on the strength of a claim that the new path works.

## Where it is enforced

- **Every schema migration declares its class.** In `omnibase_infra`, `config/migration_classes.yaml` gives each forward migration under `docker/migrations` one of three classes: `expand-only` (additive and backward-compatible with older code), `forward-only` (anything else), or `contract` (the destructive half of an expand/contract pair). `scripts/validation/check_migration_class.py` refuses an undeclared migration, a stale entry, and a destructive statement declared `expand-only`; when it cannot prove a file additive, it reports a finding. It runs as the pre-commit hook `onex-check-migration-class` and in the `node-migration-declaration-check` job of `.github/workflows/ci.yml`, whose next step checks that applied node migrations are append-only.
- **Rollback is earned, not assumed.** A `forward-only` or `contract` migration is a rollback barrier: no composition older than it is an eligible rollback candidate. The one way to lift a barrier is a recorded run of the paired down-migration in `config/migration_down_executions.yaml`, written only by `scripts/migrations/record_down_migration_execution.py`. That script applies forward, down and forward again in a fresh database, records PASS only when the down step restored the earlier catalog exactly, and binds the record to the sha256 of both scripts. The file header puts it plainly: "A down-script existing on disk lifts nothing."

## Example: shadow routing

`ModelBifrostShadowConfig` in `omnibase_infra` `src/omnibase_infra/nodes/node_llm_inference_effect/handlers/bifrost/config/bifrost_shadow.py` runs a learned routing policy "in parallel with the static rule-based routing, without affecting the actual routing decision". Each shadow decision is logged for comparison and tagged with the `policy_version` of the loaded policy; `enabled` defaults to `false`. [ADR-0009](../adrs/ADR-0009-complexity-aware-delegation-routing.md) (proposed) describes it as built but disabled and plans to activate it rather than build a new evaluator. The pattern lifecycle uses the same staging: `EnumLifecycleTier` (`src/omnibase_infra/enums/enum_lifecycle_tier.py`) promotes `observed`, `suggested`, `shadow_apply` (a dry run), `promoted`, `default`, and demotes or suppresses after repeated failures.

## What breaking it looks like

A destructive statement in a migration declared `expand-only` fails the class checker before commit and again in CI. An edit to an applied node migration fails the append-only check. An edit to either script of a recorded down-migration voids the record, and the checker fails CI until the run is repeated. Deleting an old code path without a comparison has no mechanical check; it is caught, if at all, in review against this page.

## Where the code does otherwise

The migration registry declares 298 migrations `forward-only` and 250 `expand-only`, uses no `contract` entries, and records two down-migration runs. Most non-additive schema changes are therefore rollback barriers, and recovery from them is a forward repair. That is allowed by the principle ("rollback or forward-repair plan"), but it means rollback is the exception, not the default.

## Related records

- [ADR-0027](../adrs/ADR-0027-one-application-database-domain-separation.md) applies this principle to the application database: "Migration is additive-first. Source relations remain intact until transformation, cutover, and rollback evidence pass."
- [Evidence Is a First-Class Output](evidence-is-first-class-output.md) defines the durable evidence a deletion waits on; [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md) is how an old and a new path are compared on the same input.
