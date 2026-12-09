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

A projection contract (`ModelProjectionContract`) declares what the projection does when it falls behind, and it cannot be built without making that choice. A consumer that cannot write a row for a valid event holds its place in the stream rather than moving past it, and a message the system cannot handle goes to a dead-letter topic with a reason rather than being dropped or reinterpreted.

So a developer does not wrap a write in an exception handler that carries on regardless, does not fill in a default for a field that never arrived, and does not let a reader serve stale rows unless the staleness is visible. An outage that shows up as lag is acceptable; an outage that shows up as nothing at all is not (see [Fail Fast and Loud](fail-fast-and-loud.md)).

## Where it is enforced

- **The declaration.** `ModelProjectionContract` in `omnibase_core` (`src/omnibase_core/models/projection/model_projection_contract.py`, with a copy the runtime registry uses in `omnibase_infra` at `src/omnibase_infra/models/projection/model_projection_contract.py`) has a required field with no default:

  ```python
  degraded_semantics: EnumDegradedBehavior = Field(
      ...,
      description="Behaviour when projection freshness SLA is breached. No default — must be explicit.",
  )
  ```

  `EnumDegradedBehavior` (`src/omnibase_core/enums/enum_degraded_behavior.py`) has three values: `serve_stale_with_warning`, `return_empty` and `fail_closed`. The test `test_requires_degraded_semantics_no_default` in `omnibase_core` `tests/unit/models/projection/test_model_projection_contract.py` fails if the field ever gains a default. The projections registered in `omnibase_infra` `src/omnibase_infra/models/projection/projection_contract_registry.py` all declare `serve_stale_with_warning`.
- **Marking a projection as degraded.** `ServiceFreshnessMonitor` in `omnibase_infra` `src/omnibase_infra/runtime/freshness_monitor.py` passes the contract's `freshness_source_table` and `freshness_field` to an injected query function, never some other timestamp, and compares the latest value it returns with `freshness_sla_seconds`. On a breach it emits one `ModelProjectionDegradedEvent` carrying the declared behaviour, and one `ModelProjectionRecoveredEvent` when the projection catches up, on the `onex.evt.omnibase-infra.projection-freshness-degraded.v1` and `onex.evt.omnibase-infra.projection-freshness-recovered.v1` topics.
- **Dead-lettering with a reason.** `EnumDlqFailureClass` in `omnibase_infra` `src/omnibase_infra/enums/enum_dlq_failure_class.py` says why a message left the normal path: `publisher_malformed`, `no_dispatcher`, `valid_unrouted`, `consumer_error`, `projection_wedge_exhausted` or `dispatch_deadline_exceeded`. The value travels in the dead-letter message as the optional `failure_class` field; see [DLQ message format](../architecture/dlq-message-format.md).

## Example: a projection that cannot write

In `omnibase_infra` `src/omnibase_infra/event_bus/event_bus_kafka.py`, when a projection consumes a well-formed event but its write path fails (`ProjectionNotMaterializedError`), the consumer rewinds the partition to that event's offset instead of committing past it. The feed stalls with visible lag until the write path is repaired. A record that keeps failing the same way past the configured bound (`projection_withhold_max_redeliveries`) is dead-lettered as `projection_wedge_exhausted`, so the records behind it can proceed, and the partition is released only once that dead-letter publish is confirmed. The code comment states the rule: "a record that exists nowhere is worse than a feed that is visibly stuck."

## What breaking it looks like

Committing the offset after a failed write is the classic break: lag reads zero, the table has no row, and nobody is told. A projection contract without `degraded_semantics` fails validation when it is constructed. Of the three declared behaviours, `serve_stale_with_warning` is the one that serves possibly stale rows; it stays within this principle only while the warning, or the degraded event, reaches whoever reads the data, and if neither does, stale data is presented as complete truth. Reordering is governed separately by [Ordering Must Be Explicit and Contracted](ordering-must-be-explicit.md), and readers' obligations by [Authoritative Projections Own Truth](authoritative-projections-own-truth.md).

## Where the code does otherwise

- In `omnibase_infra` source, nothing outside its own module and its tests constructs `ServiceFreshnessMonitor`. The monitor is tested, but the runtime source does not start it, so the degraded and recovered events have no producer unless something else does.
- The projections registered in `omnibase_infra` are the only ones in source described by a `ModelProjectionContract`; the projection nodes in `omnimarket` declare no `degraded_semantics`.
- No source in `omnibase_core`, `omnibase_infra` or `omnimarket` reads `degraded_semantics` to change what a reader is served. The only consumer is the freshness monitor, which copies the declared behaviour into the degraded event.
- A projection whose freshness query fails, or returns no rows, is skipped for that cycle with a log line: it is neither marked degraded nor recovered.
