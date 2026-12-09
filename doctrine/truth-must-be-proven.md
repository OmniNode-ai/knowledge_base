---
type: doctrine
status: accepted
date: "2026-05-23"
title: "Truth Must Be Proven, Not Claimed"
topics: [truth-verification]
refs:
  - doctrine/evidence-is-first-class-output.md
  - doctrine/authoritative-projections-own-truth.md
  - adrs/ADR-0002-data-verification-invocation.md
  - adrs/ADR-0005-dispatch-lifecycle-canonical.md
---

# Truth Must Be Proven, Not Claimed

Status is not truth.
Logs are not truth.
Completion signals are not truth.

Truth is established only when:

- authoritative downstream state reflects the result
- outputs are observable through approved boundaries
- results survive replay, restart, and reprocessing
- durable evidence exists outside the originating workstation

Local artifacts, scratch files, and ephemeral logs are not completion evidence.

## What this means in practice

Work is not done because a command exited 0 on the author's machine, a log line said "success" or a status field changed. It is done when a check that someone else can run, against state outside the author's workstation, shows the outcome, and when that same check would have failed without the change. A developer writes the evidence for a change as executable checks committed beside it, not as prose in a ticket or a pull request.

## Where it is enforced

- `omnibase_core` `.github/workflows/receipt-gate.yml` is a reusable workflow whose `dod-verify` job carries the verdict; a pull request that cites a ticket with no contract file fails it.
- `omnibase_core` `.github/workflows/receipt-honesty.yml` runs the `node_receipt_honesty_check_compute` node over receipt files, looking for no-op echo probes marked PASS, deferral language in PASS receipts, self-attestation and fake human verifiers.

## Current limits

- In `omnibase_core`, the receipt gate has a `shadow` input: with `shadow: "true"` the gate records its verdict as a `Shadow verdict:` line and then passes, so a repository in shadow mode counts the gate without enforcing it.

## Related

- [ADR-0019](../adrs/ADR-0019-no-self-authored-evidence.md) states the rule: the implementing agent does not author its own evidence.
- [PIVOT-0003](../pivots/PIVOT-0003-completion-requires-durable-evidence.md) records the case this page exists for: a test that a projection's row count was greater than zero passed in CI, but the rows came from a stub.
- See also [Runtime Complexity Must Be Isolated](runtime-complexity-isolated.md), [Evidence Is a First-Class Output](evidence-is-first-class-output.md), [Authoritative Projections Own Truth](authoritative-projections-own-truth.md) and [ADR-0005](../adrs/ADR-0005-dispatch-lifecycle-canonical.md).
