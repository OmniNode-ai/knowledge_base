---
type: plan
status: completed
date: "2026-05-12"
title: "Delegation thin-shim architecture: the delegate skill as a shim over one market node"
topics: [delegation, contracts, adapters, claude-code, topics]
refs:
  - architecture/delegation-dispatch.md
  - architecture/delegation-routing-contract.md
  - guides/onex-plugin-quickstart.md
  - plans/2026-09-27-shared-delegation-dispatch-port.md
summary: "Moves delegation out of the Claude Code skill and into one omnimarket node, node_delegate_skill_orchestrator, which owns the consumer-facing contract. The skill becomes a dispatch-only shim, topics come only from contract fields, and correlation ids are UUIDs. The node, its adapter and the dispatch-only skill shipped; several details changed, listed at the end."
---

# Delegation thin-shim architecture

> **Completed.** The node, the adapter and its command-line entry point shipped in `omnimarket`, and the
> delegate skill in `omniclaude` now carries no Python. Some parts were built differently or not at all;
> [What was built](#what-was-built) at the end records them. The rest of this page is the plan as it
> was written on its date.

## Problem

Delegation from the Claude Code plugin lived inside the skill. The `delegate` skill shipped a Python
runner of about 1,100 lines with five separate ways to reach the runtime, among them publishing to
the broker directly and an in-process fallback. The skill therefore knew topic names and broker
details. Topic strings were written out in Python in several places, and a set of delegation topic constants in the runtime package
duplicated what the runtime's contract already declared. Each copy could drift from the contract
without anything noticing.

The plan fixed delegation at the architecture boundary instead of inside the skill: skills become
thin shims over market nodes, all transport and runtime logic moves into the market and runtime
packages, and every cross-system dependency is declared in contract YAML and resolved from it.

## The design

`node_delegate_skill_orchestrator`, a new node in `omnimarket`, owns the consumer-facing delegation
contract. It accepts typed requests from the Claude Code and Codex adapters, validates them,
translates them into a typed runtime command through an injected dispatch port, and returns a typed
result.

```text
skill (markdown only)
  → onex-delegate (installed command)
    → Claude Code delegation adapter: resolves topics from named contract fields,
      publishes the command, waits for the correlated success or failure event
      → node_delegate_skill_orchestrator: validates, translates, dispatches through a port
        → delegation runtime
```

The skill becomes markdown only, with no business logic. It points at a stable, installed
command-line entry point, `onex-delegate`, which works from any working directory.

## Invariants

Six rules applied to every part of the plan:

1. **The handler knows no transport.** `HandlerDelegateSkill` does not know topic names, response
   topics, broker details or the internals of the Codex adapter. It produces a typed command through
   an injected port whose implementation belongs to the runtime.
2. **Topics flow from contracts.** A topic reference in Python comes from contract YAML through
   generated enums or constants. Bare `"onex.cmd.*"` and `"onex.evt.*"` literals are forbidden
   outside contract YAML, generated topic files and explicit test fixtures.
3. **`emitted_at` is envelope metadata only.** It is never used for replay ordering or for reducer
   state transitions.
4. **Correlation ids are UUID strings.** The projection stores the UUID string as it is, and the
   adapter rejects a non-UUID `--correlation-id`.
5. **Failed delegations are projected.** A failure must not disappear from the metrics.
6. **Raw prompt and response text must stay optional to keep.** Storing `prompt_text` and
   `response_text` serves internal observability; a customer-facing mode needs to configure or redact
   it. This plan did not implement redaction, but it must not make redaction structurally impossible.

## Why new request and response models

The node got its own request and response models rather than reusing existing ones:

- **Not the runtime's `ModelDelegationRequest`.** That model is internal to the runtime. It carries
  pipeline fields a consumer should not set (`emitted_at`, `output_schema_key`, `compliance_budget`)
  and lacks the fields a consumer does provide (`source`, `cwd`, `wait`, `metadata`).
- **Not the Codex adapter's request envelope.** It is Codex-specific, with a generic
  `command_name` and `payload`; delegation needs a validated `task_type` and routing that knows its
  source.
- **Not the Codex adapter's response envelope.** It is a transport-level result (`ok`,
  `command_topic`, `dispatch_result`, `output_payloads`), while a delegation result is domain-level
  (`provider`, `model_name`, `quality_gate_passed`, metrics). The two sit at different abstraction
  layers.

The planned request model was frozen and rejected unknown fields. It took a non-empty `prompt`, a
`task_type` from a closed list (three types to start: `test`, `document`, `research`), a `source`
from the registered adapters (`claude-code`, `codex`), an optional `cwd`, `wait`, a bounded
`max_tokens`, a UUID `correlation_id` generated when absent, and string `metadata`. The response
carried `status` (`completed`, `failed` or `timeout`), the correlation id, provider, model name,
response text, `quality_gate_passed`, token and cost metrics, and an error message.

## The contract

The contract is the single source of truth for the node's topics, models, handler wiring, timeouts,
task taxonomy and cross-repository dependencies. Its central choice is **named fields instead of list
positions**: the adapter reads the command topic and the two terminal topics by name, never as
`subscribe_topics[0]`.

```yaml
allowed_task_types: [test, document, research]

runtime_dispatch:
  command_topic: onex.cmd.omnimarket.delegate-skill.v1
  terminal_events:
    success: onex.evt.omnimarket.delegate-skill-completed.v1
    failure: onex.evt.omnimarket.delegate-skill-failed.v1
  default_timeout_ms: 300000
  max_timeout_ms: 900000

timeout_behavior:
  default_ms: 300000
  max_ms: 900000
  terminal_response:
    status: timeout
    error_message: "Delegation timed out before runtime completion"

cross_repo_dependencies:
  - repo: omnibase_infra
    node: node_delegation_orchestrator
    contract_name: node_delegation_orchestrator
    compatibility: ">=0.3.0"
    required_topics: [onex.cmd.omnibase-infra.delegation-request.v1]
    terminal_events:
      - onex.evt.omnibase-infra.delegation-completed.v1
      - onex.evt.omnibase-infra.delegation-failed.v1
```

The rest of the contract declared the input and output models, one runtime profile owning the command
topic, the handler routing and the recoverable and non-recoverable error types. The `allowed_task_types`
list and the request model's `task_type` values must match. A dependency's package version constraint
and its contract `compatibility` constraint are independent and are not to be conflated.

## The handler: a domain translator behind a port

The handler translates a consumer request into a runtime command and nothing more. Transport belongs
to the port implementation it is given:

```python
class ProtocolDelegationDispatchPort(Protocol):
    async def dispatch(
        self, *, prompt: str, task_type: str, correlation_id: UUID,
        max_tokens: int, source_file_path: str | None,
        source_session_id: str | None, wait: bool,
    ) -> dict[str, object]: ...
```

`HandlerDelegateSkill` takes the port at construction, never a response topic. It propagates the
correlation id into the dispatch call, maps the runtime's answer onto the typed response, and turns a
dispatch exception into `status="failed"` with the error message rather than raising. It never sets
`emitted_at`. A unit test reads the handler's own source and fails if it mentions `kafka`, `topic`,
`codex`, `pattern_b`, `response_topic` or `command_topic`.

## The Claude Code adapter

The adapter is the one transport bridge between Claude Code and the node:

- It resolves the command topic and the success and failure topics from the named
  `runtime_dispatch` fields, and fails loudly with a `KeyError` when the section or a field is
  missing. It holds no topic strings of its own.
- It wraps the Codex adapter's request client internally; the Codex naming does not appear in its
  interface or in anything it prints, so the path reads as "Claude adapter, delegation dispatch,
  runtime".
- It waits for either terminal event for the same correlation id. A failure event returns
  `ok: false` with a typed error, and a timeout returns `status="timeout"`, matching the contract's
  `timeout_behavior`.
- `--compile-only` prints the exact command envelope (command topic, terminal topics, payload and
  correlation id) without publishing anything.
- It rejects a non-UUID `--correlation-id`, and it finds the contract relative to the installed
  package, not the current directory.

The node is registered under the `onex.nodes` entry-point group and the adapter as the
`onex-delegate` script, so the skill can call an installed command instead of a repository-relative
`python -m` invocation.

## Gates against drift

Four checks were planned to keep the boundary from eroding:

- **Topic-constant parity.** A test in the runtime package that enumerates every delegation topic
  constant and fails unless each one appears in the delegation runtime's contract.
- **Cross-repository dependency check.** A test that reads `cross_repo_dependencies`, loads each
  referenced contract from a checkout of the other repository, and fails when a required topic or
  terminal event is missing. Its failure message names the contract path and a hash prefix of the
  contract content, so the drift can be inspected.
- **No bare topic literals.** A CI script that scans the market package's Python for bare
  `onex.cmd.` and `onex.evt.` strings, allowing declared `topics.py` constant files, contracts and
  test fixtures.
- **No business logic in the skill.** A guardrail that fails if the skill's old Python directory
  returns, if any Python file sits under the skill, or if a code block in the skill's markdown imports
  a broker client, an HTTP library or `subprocess`. It scans code blocks only, not prose, so a sentence
  such as "this skill does not use subprocess" cannot trip it.

## Removing the skill-local runner

The runner and its three test modules were to be deleted only after the same behaviour was covered
on the market side: topic resolution from the contract, compile-only not publishing, dispatch of the
canonical request, and the typed failure response. Any behaviour without equivalent coverage got a
new market-side test first. Deleting coverage because the old path was going away was ruled out.

## End-to-end proof

The last part of the plan proved the chain without any skill-local Python. The same correlation id
had to appear in the adapter's output and in the delegation projection row, with `task_type`,
provider and model name filled in. An invalid task type and a non-UUID correlation id each had to
exit non-zero before anything was published. A final proof run wrote its adapter response and
projection row to a durable evidence record.

## What was built

Checked against the public source of `omnimarket`, `omnibase_infra`, `omnibase_core` and `omniclaude`
in December 2026.

**Built as planned, then extended:**

- `node_delegate_skill_orchestrator` is in `omnimarket` at
  `src/omnimarket/nodes/node_delegate_skill_orchestrator/`. Its contract keeps the named
  `runtime_dispatch` fields, the five-minute default and fifteen-minute maximum, the
  `timeout_behavior` block with a `timeout` terminal response, and `cross_repo_dependencies`. The
  [delegation dispatch page](../architecture/delegation-dispatch.md) describes where the node sits
  today.
- The task taxonomy grew from three types to twenty, and `source` also accepts `external-client`. The
  request and response models moved to `omnimarket.models.delegation.wire`.
- `HandlerDelegateSkill` takes an injected dispatch port, and the unit test that reads the handler
  module's source for transport words is in place. The port's signature has grown since. A generic
  dispatch port protocol was later added to `omnibase_core`; the
  [shared delegation dispatch port plan](2026-09-27-shared-delegation-dispatch-port.md) records that
  design.
- The adapter is `omnimarket.adapters.claude_code.delegate`, installed as the `onex-delegate` script.
  It resolves topics from the named fields, rejects a non-UUID correlation id and supports
  `--compile-only`.
- The delegate skill in `omniclaude` (`plugins/onex/skills/delegate/`) holds only `SKILL.md` and
  `prompt.md`. The old runner is gone, and a unit test asserts that it stays gone and that the prompt
  carries none of the old transport tokens. That test is the guardrail; the separate shell script
  the plan described was not written.
- The bare-topic-literal gate is `scripts/ci/check_no_hardcoded_topics.py` in `omnimarket`, and the
  cross-repository check is `tests/ci/test_cross_repo_contract_deps.py`.
- The delegation projection node subscribes to the node's failure topic as well as its success
  topic, so failed delegations are projected.

**Built differently:**

- The skill does not call `onex-delegate`. It runs `onex delegate`, a command from `omnibase_infra`
  that resolves the node's packaged contract and runs the node in its own process through
  `RuntimeLocal`. The
  [quickstart](../guides/onex-plugin-quickstart.md) documents that command.
- The delegation runtime node, `node_delegation_orchestrator`, now lives in `omnimarket` rather than
  `omnibase_infra`, and the contract's cross-repository dependency names it with version 2 terminal
  topics.

**Not built:**

- The topic-constant parity test. Instead, the duplicated delegation topic constants were removed
  from the runtime package, which leaves nothing to keep in parity.
- The two end-to-end test modules this plan named, including the proof run that wrote an evidence
  record, are not in the repository under those names.
- Redaction of stored prompt and response text was out of this plan's scope, as invariant 6 says.
