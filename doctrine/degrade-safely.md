---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Degrade Safely"
topics: [failure-handling]
refs: [doctrine/fail-fast-and-loud.md, doctrine/authoritative-projections-own-truth.md]
---

# Degrade Safely

When failure occurs, correctness takes priority over availability.

The system may:

- delay processing
- quarantine invalid events
- dead-letter malformed inputs
- mark projections as degraded explicitly

The system must not:

- silently drop events
- guess missing state
- reorder without authority
- present degraded data as complete truth

## What this means in practice

A developer does not wrap a write in an exception handler that carries on regardless, does not fill in a default for a field that never arrived, and does not let a reader serve stale rows unless the staleness is visible. An outage that shows up as lag is acceptable; an outage that shows up as nothing at all is not (see [Fail Fast and Loud](fail-fast-and-loud.md)).

## Where it is enforced

- `omnibase_core` `src/omnibase_core/models/projection/model_projection_contract.py`: `ModelProjectionContract` has a required `degraded_semantics` field with no default, so a projection contract without it fails validation when it is constructed.
- `omnibase_infra` `src/omnibase_infra/event_bus/event_bus_kafka.py`: when a projection consumes a well-formed event but its write path fails, the consumer rewinds the partition to that event's offset instead of committing past it, and the feed stalls with visible lag until the write path is repaired.
- `omnibase_infra` `src/omnibase_infra/enums/enum_dlq_failure_class.py`: `EnumDlqFailureClass` says why a message left the normal path.

## Current limits

- In `omnibase_infra` source, nothing outside its own module and its tests constructs `ServiceFreshnessMonitor`, and the runtime source does not start it, so the degraded and recovered events have no producer unless something else does.
- In `omnibase_infra`, a projection whose freshness query fails, or returns no rows, is skipped for that cycle with a log line: it is neither marked degraded nor recovered.

## Related

Reordering is governed separately by [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md), readers' obligations by [Authoritative Projections Own Truth](authoritative-projections-own-truth.md), and the dead-letter message by [DLQ message format](../architecture/dlq-message-format.md).
