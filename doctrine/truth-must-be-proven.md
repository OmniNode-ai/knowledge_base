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

Work is not done because a command exited 0 on the author's machine, a log line said "success" or a status field changed. It is done when a check that someone else can run, against state outside the author's workstation, shows the outcome, and when that same check would have failed without the change.

A developer writes the evidence for a change as executable checks committed beside it, not as prose in a ticket or a pull request. They do not sign off their own work as verified. They pick the proof mode the claim needs: replay validation, contract validation, static validation, or runtime evidence where the claim depends on the running system (see [Runtime Complexity Must Be Isolated](runtime-complexity-isolated.md)). Mocks and simulations are fine for unit validation; they do not prove system truth.

## Where it is enforced

- **The receipt gate.** `omnibase_core` `.github/workflows/receipt-gate.yml` is a reusable workflow. A pull request must cite a ticket in its title whose contract file, `contracts/<ticket>.yaml`, sits in the repository at the pull request's head. Pull requests from a dependency bot are exempt, and so are dependency-pin, version-bump and release-cut changes from the platform's writer app. The pinned verifier, the `omnimarket` node `node_dod_verify`, runs the contract's `dod_evidence` checks that the pull request adds or changes at the head, and runs those bound to an acceptance criterion again at the merge base, with the pull request's test side laid over it, as a control that must fail. A check that passes without the change proves nothing about it. The `dod-verify` job carries the verdict. This is what "durable evidence outside the originating workstation" means in practice: the checks live in the repository and run in CI.
- **Receipts that resist self-attestation.** `ModelDodReceipt` (`omnibase_core` `src/omnibase_core/models/contracts/ticket/model_dod_receipt.py`; the receipt type that [ADR-0028](../adrs/ADR-0028-receipt-type-consolidation.md) consolidates onto) enforces its rules when it is built: a PASS whose `verifier` is the same as its `runner` is downgraded to ADVISORY; a PASS from a `file_exists` check is downgraded, because "File presence proves a write, not that the behavior under test occurred"; and an executed check (`command`, `test_passes`, `endpoint`, `grep` or `runtime_readback`) with an empty `probe_stdout` is rejected unless it is still PENDING. [ADR-0019](../adrs/ADR-0019-no-self-authored-evidence.md) states the rule behind the first: the implementing agent does not author its own evidence.
- **Receipt honesty.** `omnibase_core` `.github/workflows/receipt-honesty.yml` runs the `node_receipt_honesty_check_compute` node over receipt files, looking for no-op echo probes marked PASS, deferral language in PASS receipts, self-attestation and fake human verifiers.
- **Approved boundaries for data checks.** [ADR-0002](../adrs/ADR-0002-data-verification-invocation.md) makes the `omnimarket` `node_data_verification` terminal event on the bus the only valid source of a `rendered_output` receipt whose verification method is `data_verification`; a local command-line run of the node remains a debugging and CI fallback but "must not be used to satisfy a DoD receipt for a real ticket".

## Example

[PIVOT-0003](../pivots/PIVOT-0003-completion-requires-durable-evidence.md) records the case this page exists for: an integration test checked that a projection's row count was greater than zero, CI passed, and the work was closed, but the rows came from a stub rather than from real registration events. Under the receipt gate a check like that, once bound to an acceptance criterion, is held to the merge-base control: if it also passes without the change, the gate fails. The feature needed accurate, current data from real events in the projection, and that is what a proving check reads.

## What breaking it looks like

A pull request that cites a ticket with no contract file fails `dod-verify`. A bound check that passes with or without a change to product code fails the merge-base control. A receipt whose author verified their own work is not a PASS. A probe that captured no output is rejected when the receipt is built.

## Where the code does otherwise

- The receipt gate has a `shadow` input. With `shadow: "true"` the gate records its verdict as a `Shadow verdict:` line and then passes, so a repository in shadow mode counts the gate without enforcing it. The callers in `omnibase_core`, `omnibase_infra`, `omnibase_spi`, `omniclaude`, `omnidash`, `omniintelligence`, `omnimarket` and `omnimemory` pass `"false"` or leave it unset.
- A pull request whose diff touches only tests and its cited contracts skips the must-fail control, because there is no earlier product behaviour to compare against; its checks must still pass at the head.
- The gate runs the checks a contract declares and nothing else, so "results survive replay, restart, and reprocessing" holds only where a contract's checks exercise it.

## Related

[Evidence Is a First-Class Output](evidence-is-first-class-output.md) lists what counts as evidence; [Authoritative Projections Own Truth](authoritative-projections-own-truth.md) defines the downstream state a check should read; [ADR-0005](../adrs/ADR-0005-dispatch-lifecycle-canonical.md) applies the principle to dispatch: the typed lifecycle events are the authoritative record, and file records are projections derived from them.
