---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Ingestion and Interpretation Are Separate"
topics: [ingestion-boundaries]
refs:
  - doctrine/state-is-materialized-projection.md
  - doctrine/deterministic-under-replay.md
  - doctrine/contracts-define-reality.md
  - adrs/ADR-0003-registration-runtime-registry-boundary.md
---

# Ingestion and Interpretation Are Separate

Transport is not state logic.

Event consumers may:

- validate envelope integrity
- validate schema compatibility
- deduplicate by message identity where defined
- route malformed messages to dead-letter or quarantine
- deliver events

Event consumers must not:

- apply projection reducers
- infer authoritative system state
- encode view-specific truth semantics

Projection services:

- sequence events
- apply reducers
- materialize state

Mixing transport and projection semantics creates nondeterminism.

## What it means in practice

The code that takes an event off the bus decides whether it can be delivered and delivers it; it does not decide what the event means. Envelope checks, schema validation, duplicate detection and dead-lettering belong to the transport and dispatch layer, and reducers and the derivation of state belong to a projection handler that a contract names. The transport never fills in a fact the producer did not record, such as an event time or a tenant.

## Where it is enforced

- In `omnibase_infra`, `EnumDlqFailureClass` (`src/omnibase_infra/enums/enum_dlq_failure_class.py`) names why a message was dead-lettered, such as `PUBLISHER_MALFORMED` (the payload failed validation for every candidate model), which the dispatch engine assigns.
- In `omnibase_infra`, `_extract_projection_envelope_timestamp` in `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py` passes on the producer's `envelope_timestamp` only when it is a timezone-aware `datetime`, and otherwise returns `None`.
- In the same module, `_extract_projection_envelope_tenant` does the same for the tenant, and when a value is absent no key is injected.

## Current limits

- In `omnibase_infra`, `RuntimeHostProcess` (`src/omnibase_infra/runtime/runtime_host_process.py`) owns the event bus and routes incoming envelopes to handlers in the same process, so this principle is about which code owns which step, not about running them in separate services.

## Related records

- [PIVOT-0001: Ingestion Is Not Interpretation](../pivots/PIVOT-0001-ingestion-is-not-interpretation.md) records where this principle came from.
- [ADR-0003: Registration Runtime / Registry Boundary](../adrs/ADR-0003-registration-runtime-registry-boundary.md) and [ADR-0004: Registry-Owned Consumer Surface](../adrs/ADR-0004-registry-owned-consumer-surface.md) apply it.
- [Message Dispatch Engine Architecture](../architecture/message-dispatch-engine.md) and [Dead Letter Queue (DLQ) Message Format](../architecture/dlq-message-format.md) describe the dispatch and dead-letter side of the line.
- [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md) is the neighbouring principle.
