---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Evidence Is a First-Class Output"
topics: [evidence-systems]
refs:
  - doctrine/truth-must-be-proven.md
  - doctrine/fail-fast-and-loud.md
  - doctrine/runtime-complexity-isolated.md
  - adrs/ADR-0002-data-verification-invocation.md
  - adrs/ADR-0005-dispatch-lifecycle-canonical.md
---

# Evidence Is a First-Class Output

Every externally visible operation, state transition, deployment, and completion claim must produce durable, inspectable evidence.

Evidence may include:

- projection snapshots
- event receipts
- reducer outcomes
- validation artifacts
- replay verification outputs
- consistency checksums

Approved evidence surfaces include:

- OCC receipts and contracts
- CI checks and pipelines
- pull requests and review records
- committed manifests
- approved artifact storage

Ticket comments and attachments may link to evidence, but are not themselves evidence of current behaviour. See the non-authoritative surfaces in the [verification doctrine](../reference/omniclaude-verification-doctrine.md).

For a delegation run, the run folder's `receipt.json` records the provider or server, the model and the status; see [what OmniNode is](../guides/what-is-omninode.md). What a receipt does not establish is set out in the [public proof index](../reference/public-proof-index.md).

Evidence must:

- exist outside ephemeral runtime state
- be accessible through approved system boundaries
- support independent verification of completion claims

A task is not complete without durable evidence.
