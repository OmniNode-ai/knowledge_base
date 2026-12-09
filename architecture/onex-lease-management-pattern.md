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

In ONEX the word "lease" appears in three places. Only one of them is a single-writer mechanism, and its own contract says it has no production construction site yet. This page describes each so you know which to rely on.

## 1. `lease_id` and `epoch` on actions and intents: labels only

[ModelAction](onex-model-action-architecture.md) has two required fields, `lease_id: UUID` and `epoch: int` (0 or more). [ModelIntent](onex-model-intent-architecture.md) has the same two fields as optional, and only warns when `epoch` is set without `lease_id`. Their descriptions speak of proving orchestrator ownership and of optimistic concurrency.

What the code does with them today:

- The workflow executor (`omnibase_core/utils/util_workflow_executor.py`) creates every action with a fresh `lease_id=uuid4()` and `epoch=0`, so actions of one workflow do not share a lease and the epoch never advances.
- No code in `omnibase_core` or `omnibase_infra` reads an action's or intent's `lease_id` or `epoch` to accept or refuse it.
- `NodeOrchestrator`'s documentation lists lease-based coordination with external state stores as a future direction, not a current feature.
- `EnumCoreErrorCode.ORCHESTRATOR_EXEC_LEASE_EXPIRED` ("Orchestrator: action lease expired during execution") is defined, but nothing in `omnibase_core` raises it.

Treat these fields as metadata you must fill in, not as protection.

## 2. Runtime placement: elected primaries with an epoch fence

The real single-writer design is runtime placement, split between a contract declaration in `omnibase_core` and an etcd-backed implementation in `omnibase_infra`.

**The contract says which nodes need one writer.** A node contract has a `placement` block (`ModelContractPlacement`, `omnibase_core/models/contracts/model_contract_placement.py`) with a `mode` of `any` or `primary`. When the block is omitted, ORCHESTRATOR and REDUCER nodes default to `primary` and every other node kind to `any`. An `any` node is meant to run on every runtime; a `primary` node only on the one elected runtime.

**The runtime elects that one.** The handlers in `omnibase_infra/handlers/placement/` implement it in four parts:

1. **Session** (`HandlerPlacementSession`). Each runtime holds one etcd lease with a short TTL (4 seconds by default) and writes a membership key under `/onex/placement/members/` bound to it. The runtime keeps a local deadline of `sent + TTL - margin`, where `sent` is the moment it sent the grant or keepalive request, and it acts only before that deadline. Because the deadline falls before the store can expire the lease, a runtime stops before another runtime can be granted the same key.
2. **Election** (`HandlerPlacementElection`). For each `primary` node, a runtime tries one atomic create-if-absent of the key `/onex/placement/primary/<node name>`, bound to its session lease. If it wins, the etcd revision of that write becomes its **epoch**. It is "acting" only while it holds an epoch and is inside its deadline, and it steps down when a read finds the key gone or held by someone else.
3. **Fence** (`HandlerPlacementRuntime`). Three tasks run while the runtime is up: keepalive renews the session and re-reads every held leader key; election campaigns for every `primary` node not yet held; fence stops, on every tick, any node whose election is no longer acting. The fence reads only the local clock, so a hung etcd call cannot delay it. A runtime that cannot reach etcd never starts a `primary` node, and a newly elected primary first rebuilds the node's projection before it consumes input.
4. **Write guard** (`HandlerPlacementEpochGuard`). Every command a primary issues is a `ModelPlacementCommand` carrying `node_key`, `placement_epoch` (greater than 0), `runtime_key` and `body`. A receiving target keeps the highest epoch it has accepted for each node and refuses any command with a lower one, so a write sent by a primary just before it was fenced cannot land after a newer primary's writes.

The timings come from the `placement_runtime.profiles` block of `omnibase_infra/nodes/node_placement_runtime_effect/contract.yaml` (for example `ttl_s: 4`, `margin_s: 1.5`, `fence_tick_s: 0.1` for the `inmemory` profile, and `ttl_s: 6`, `margin_s: 2.0` for `redpanda`).

**Current limit.** That contract's own metadata says the runtime has no production construction site yet, with `RegistryInfraPlacementRuntime` in the same node as the wiring point. In the `omnibase_infra` source, only that registry's `build` method constructs `HandlerPlacementRuntime`, and nothing constructs `HandlerPlacementEpochGuard`. Do not assume the election and the epoch fence described above are running in a deployed runtime.

## 3. `leases` in a contract: declared lease kinds

A node contract can also list lease kinds it uses, in `leases: list[ModelContractLease]` (`omnibase_core/models/contracts/model_contract_lease.py`):

| Field | Type | Limits |
|---|---|---|
| `kind` | `str` | required, at least 1 character |
| `max_ttl_s` | `int` | required, greater than 0; the maximum grant TTL in seconds |
| `capacity` | `int \| None` | optional, greater than 0 when set |
| `renewable` | `bool \| None` | optional |

The model is frozen and rejects unknown fields, so a malformed declaration fails when the contract is loaded. It is a declaration only: nothing in `omnibase_core` or `omnibase_infra` reads a contract's `leases` list, and it is unrelated to the `lease_id` field on actions.

## Summary for a node author

- Declare `placement` (or rely on the default) for any node that needs a single writer; that is where single-writer intent is recorded.
- Fill in `lease_id` and `epoch` on a hand-built `ModelAction` because the model requires them, but do not expect anything to check them.
- Make effect handlers idempotent. A batch of intents that fails part-way can be delivered again, so an intent can run more than once (see [ModelIntent Architecture](onex-model-intent-architecture.md)), and no lease prevents the repeat.
