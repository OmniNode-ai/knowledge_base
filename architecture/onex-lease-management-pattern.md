---
type: architecture
status: accepted
date: "2026-09-02"
title: "Lease Management Pattern"
topics:
  - omnibase-core
  - lease
  - management
  - pattern
refs: []
---

# Lease Management Pattern

## The problem a lease solves

Some nodes must have exactly one writer at a time. An orchestrator that drives a workflow, or a reducer that owns a piece of state, gives wrong results if two copies on two machines act on the same input at once. The usual answer in distributed systems is a lease: a time-limited grant of ownership from a shared store, plus an epoch, a number that grows each time ownership changes hands, so that anyone receiving a command can refuse one sent by an owner that has since been replaced.

## How it works

1. **`lease_id` and `epoch` on actions and intents.** [ModelAction](onex-model-action-architecture.md) has two required fields, `lease_id: UUID` and `epoch: int` (0 or more). [ModelIntent](onex-model-intent-architecture.md) has the same two fields as optional, and only warns when `epoch` is set without `lease_id`. The workflow executor (`omnibase_core/utils/util_workflow_executor.py`) creates every action with a fresh `lease_id=uuid4()` and `epoch=0`, so actions of one workflow do not share a lease and the epoch never advances.
2. **Runtime placement.** The real single-writer design is runtime placement, split between a contract declaration in `omnibase_core` and an etcd-backed implementation in `omnibase_infra`. Declare `placement` (or rely on the default) for any node that needs a single writer; that is where single-writer intent is recorded.

This page does not cover whether a given deployment runs the placement implementation.

## Where it lives

- `omnibase_core`: the `lease_id` and `epoch` fields on `ModelAction` and `ModelIntent`, and the workflow executor in `omnibase_core/utils/util_workflow_executor.py`.
- `omnibase_infra`: the placement handlers in `omnibase_infra/handlers/placement/`.

## Current limits

- **omnibase_core and omnibase_infra.** No code in `omnibase_core` or `omnibase_infra` reads an action's or intent's `lease_id` or `epoch` to accept or refuse it.
- **omnibase_core.** `NodeOrchestrator`'s documentation lists lease-based coordination with external state stores as a future direction, not a current feature.
- **omnibase_core.** `EnumCoreErrorCode.ORCHESTRATOR_EXEC_LEASE_EXPIRED` ("Orchestrator: action lease expired during execution") is defined, but nothing in `omnibase_core` raises it.
