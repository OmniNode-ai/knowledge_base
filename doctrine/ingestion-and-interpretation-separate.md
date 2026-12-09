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

## What this means in practice

The code that takes an event off the bus decides whether it can be delivered and delivers it; it does not decide what the event means. A developer:

- puts envelope checks, schema validation, duplicate detection and dead-lettering in the transport and dispatch layer;
- puts reducers and the derivation of state in a projection handler that a contract names;
- never lets the transport fill in a fact the producer did not record, such as an event time or a tenant.

## Where the line sits today

The line is between pieces of code, not between processes. In `omnibase_infra`, `RuntimeHostProcess` (`src/omnibase_infra/runtime/runtime_host_process.py`) owns the event bus and routes incoming envelopes to handlers in the same process, through `MessageDispatchEngine` (`src/omnibase_infra/runtime/message_dispatch_engine.py`). The dispatch engine validates and routes; the handler the node's contract names does the interpreting. A contract that consumes events to build a projection or an audit record says so with `event_bus.consumer_purpose: projection` or `audit`, as `node_validation_ledger_projection_compute` and `node_ledger_projection_compute` do.

## Where it is enforced today

- **Malformed and unroutable input is classified, not interpreted.** `EnumDlqFailureClass` (`src/omnibase_infra/enums/enum_dlq_failure_class.py`) names why a message was dead-lettered: `PUBLISHER_MALFORMED` (the payload failed validation for every candidate model), `NO_DISPATCHER`, `VALID_UNROUTED`, `CONSUMER_ERROR`, `PROJECTION_WEDGE_EXHAUSTED` and `DISPATCH_DEADLINE_EXCEEDED`. The dispatch engine assigns `publisher_malformed`.
- **Duplicate detection, where a contract defines it.** The event ledger's `node_ledger_write_effect` contract describes a `(topic, partition, kafka_offset)` unique constraint for idempotent writes, and the registration projector's contract maps `last_applied_event_id` from the envelope's message id, although the only code that sets that column, the registration orchestrator's reducer service, fills it with an id it generates.
- **A projection consumer must have something that applies its results.** In `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`, a contract that declares handler routing, subscribes to topics and declares `consumer_purpose` `audit` or `projection`, but has no result applier, is wired as `FAILED`, not skipped, with the reason that "it would consume offsets and drop every intent". With `ONEX_WIRING_STRICT_MODE` set to `1`, `service_kernel.py` asserts after wiring that no contract failed, so the runtime does not boot.

## An example: the transport does not invent facts

`handler_wiring.py` passes the producer's facts from the envelope to the projection handler. `_extract_projection_envelope_timestamp` returns the producer's `envelope_timestamp` only when it is a timezone-aware `datetime`, and otherwise `None`: "never `now()`, never an invented time". `_extract_projection_envelope_tenant` does the same for the tenant and states the rule in one line: "Attribution is producer-recorded or it does not exist." When the value is absent, no key is injected, so a reader that finds nothing refuses rather than being handed a value the runtime chose.

## What breaking it looks like

A consumer that applies a reducer while reading the topic, or stamps a missing event time with its own clock, makes state depend on which process consumed the event and when. Replaying the same events then gives different state (see [Systems Must Be Deterministic Under Replay](deterministic-under-replay.md)). A projection consumer that is declared but never wired to a result applier would read and commit offsets while writing nothing; the `FAILED` wiring outcome above is how that case is caught.

## Where the code does otherwise

Transport and interpretation share one runtime process, so this principle is about which code owns which step, not about running them in separate services. Strict wiring mode is a deployment setting, off unless `ONEX_WIRING_STRICT_MODE` is `1` or `true`; `omnibase_infra`'s base compose file defaults it to `0`, and its dev-lane and stability-test compose files set it to `1`. Without it, a `FAILED` wiring outcome is logged as a warning and the runtime still boots.

## Related records

- [PIVOT-0001: Ingestion Is Not Interpretation](../pivots/PIVOT-0001-ingestion-is-not-interpretation.md) records where this principle came from.
- [ADR-0003: Registration Runtime / Registry Boundary](../adrs/ADR-0003-registration-runtime-registry-boundary.md) and [ADR-0004: Registry-Owned Consumer Surface](../adrs/ADR-0004-registry-owned-consumer-surface.md) apply it.
- [Message Dispatch Engine Architecture](../architecture/message-dispatch-engine.md) and [Dead Letter Queue (DLQ) Message Format](../architecture/dlq-message-format.md) describe the dispatch and dead-letter side of the line.
