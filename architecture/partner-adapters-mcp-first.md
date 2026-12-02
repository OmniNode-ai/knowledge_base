---
type: architecture
status: draft
date: "2026-12-01"
title: "Technical Design: Partner Adapters, MCP First and OpenAPI When Needed"
topics: [partner-adapters, mcp, openapi, effect-contracts]
refs: []
summary: "One integration system instead of one SDK per partner: a workflow calls a stable effect contract, and a reviewed binding tells a shared runner whether to call the partner's MCP tool or an HTTP operation. The workflow never sees the difference; the receipt records it."
---

# Technical Design: Partner Adapters, MCP First and OpenAPI When Needed

> **Draft proposal, under review.** This design has not been accepted. It will change as review findings are applied, and nothing here describes shipped behavior.

Revised after one review pass; the findings are applied below.

Build one integration system, not one SDK per partner: a workflow calls a stable effect contract, and a reviewed binding tells a shared runner whether to call the partner's MCP tool or an HTTP operation. The workflow never sees the difference; the receipt records it.

## Verdict

The direction is right and I would build it: one runner per transport plus reviewed bindings scales to many partners, where one SDK per partner does not. It also matches what we already have, an effect contract with typed success and failure outcomes, a receipt, and a cold-run quickstart an outside agent passed this week. I would change four things before it goes out.

| Change | Why |
| --- | --- |
| Pick the transport by output, not MCP by default | Many MCP tools return prose for a model to read. A deterministic workflow needs structured results. Use MCP when the tool declares an output schema and returns structured content; use the OpenAPI operation when it does not and one exists. |
| Make the receipt and the failure outcome part of the contract from step 1 | Not found, unauthorized, timeout and invalid response must land as typed failures, never as a success with empty fields. Our runtime now routes failures to the failure outcome by default, so this costs nothing extra. |
| Treat partner credentials as a first-class piece of work | Remote MCP servers authorize with OAuth, which means consent screens, token refresh and revocation per tenant. The plan names a credential reference but not who runs that flow. It reuses the store and the own-key pattern the gateway already uses. |
| Sequence it after our current launch | MCP work is lower priority than the launch this week. Step 1 (contract and fixtures) can start now because it touches nothing the launch needs; steps 2 onward start after launch. |

What I would keep exactly as written: bindings pinned by schema fingerprint, tool descriptions and results treated as data, no inferred permissions or retry safety, and `outcome_unknown` with no automatic retry for writes.

## How it fits

```mermaid
flowchart LR
    accTitle: Partner adapter call path
    accDescr: One contract, two runners. A workflow calls an effect contract. A reviewed binding selects either the MCP runner, which calls the partner MCP server, or the HTTP runner, which calls the partner HTTP API. Both runners produce a receipt that is returned to the workflow.

    WF[Workflow] --> EC[Effect contract]
    EC --> RB[Reviewed binding]
    RB --> MR[MCP runner]
    RB --> HR[HTTP runner]
    MR --> PM[Partner MCP server]
    HR --> PH[Partner HTTP API]
    MR --> RC[Receipt]
    HR --> RC
    RC --> WF
```

The workflow and contract never change per partner; only the reviewed binding does, and the receipt records which runner and which partner call actually ran. The partner credential is a tenant reference the runner resolves from our store at call time, the same pattern the gateway uses for customers' own model keys. This is us calling partners' MCP servers; exposing our own nodes as an MCP server is separate work that shares only the registry.

**Who owns what.** We own the protocol: the contract, the two runners, the generator, the checks a binding must pass, and the acceptance fixtures, which we control so a partner cannot pass by editing their own tests. The partner owns their binding: they generate it with our generator, keep it current when their side changes, and submit each revision. During the pilot, a revision that changes what runs (tool, destination, scopes or mapping) needs one of us to approve it before it goes live; anything else is admitted by the checks alone. Approved revisions are immutable in the bindings repository, turning one on for a tenant is a setting in the store, and every binding can be switched off or rolled back to its last approved revision. Once the checks have caught every bad revision in the pilot, execution changes move to the checks alone too. Our side changes only when the protocol does, which is what keeps this scalable as partners are added.

## The plan, filled in

Five steps, read-only until the pilot proves the process. Effort is worker-days of agent time with a person reviewing, assuming a partner sandbox is ready when that step starts.

1. **One contract and its fixtures.** `get_ticket(ticket_id) → {id, url, state}` as an effect contract, reusing the existing ticket contract fields where they fit. One synthetic ticket and the expected cases: found, not found, unauthorized, timeout, invalid response, an unmapped state value and upstream unavailable. Each failure is a typed failure outcome with its own reason code; the workflow and fixtures name no partner. **Done when:** the workflow passes against a fake adapter, and each fixture asserts its exact reason code and a receipt carrying the request's correlation id, so a runner that collapses every error into one generic failure fails the test. About 2 days.
2. **A thin slice on the first sandbox's own transport.** Before any generator or second runner: one hand-written, reviewed binding for whichever transport the first qualifying sandbox offers (MCP or HTTP), and the runner for that transport only. Credentials are on this path, not after it: confirm the sandbox's actual auth flow (MCP authorization is optional; many servers take a scoped token, others need OAuth) and name its owner on our side before estimating. Each credential is bound to the tenant, the partner account, the approved resource and its scopes, resolved at call time from the store; calls, redirects and any OAuth discovery go only over HTTPS to the approved destination; logs and traces redact secrets. For MCP: pin the SDK and protocol revision, refresh the approved tool's descriptor before each call during the pilot, validate structured output against the declared schema, and handle `isError` and protocol errors before any success mapping; a tool with no output schema needs a reviewed decoder for one fixed format, or we use its HTTP operation. Test both JSON and streamed responses, disconnects and timeouts. **Done when:** a real sandbox lookup returns the expected ticket and receipt, and an unapproved or changed tool, a mismatched tenant, a changed destination and a missing credential each stop the call with zero requests sent and no credential leaving. About 5 days, plus OAuth work if the sandbox needs it (3 to 5 more).
3. **The generator, and the second runner.** For OpenAPI 3.1: select operations by method and path (an `operationId` is a convenience, not required), resolve references from a pinned local bundle, and compile the effective server, inherited parameters, serialization, security and response schemas into the binding; reject constructs we do not support. Fixtures cover an operation with no id, inherited parameters, server and security overrides, and an unsupported construct. For MCP: generate the draft binding from the approved tool's schemas, or document hand authoring for the pilot. The mapping lives apart from generated files so regeneration never overwrites it; permissions and retry safety are never inferred. **Done when:** the same inputs produce byte-identical outputs twice, and the same contract cases run through both runners give identical normalized successes, typed failures and receipt fields, against real sandboxes before we call it a live swap. About 5 days.
4. **Partner onboarding.** We ask for an MCP endpoint or an OpenAPI file, a sandbox, and one read operation users should try. We give them the generator: it reads their MCP server or OpenAPI file and produces a draft binding, fixtures and a five-minute quickstart. They fix the mapping, own the binding from then on, and submit each revision; we return a redacted receipt from the first verified run. The partner's agent may use our context pack (contract schema, the adapter guide, a worked example) to propose a mapping, but it gets no credentials and no power to activate anything; remote descriptions and results can never pick a tool, a destination or a follow-up request. Every mapping error or missing example a partner reports becomes a regression fixture, and an outside agent cold-runs each quickstart from a clean environment before it ships. **Done when:** a second partner binds a different provider's operation to the same `get_ticket` contract with no runner changes, cold-run from a clean environment with a live redacted receipt, and we record time to first verified receipt and every manual step. About 3 days of build, then elapsed time per partner.
5. **Writes and the marketplace, after the pilot.** Writes need explicit approval, narrow scopes, and independent evidence of the outcome. Before sending, persist the logical operation id, the request identity, the partner's idempotency key where they document its scope and retention, and the dispatch state. A timeout, unusable reply, disconnect or crash after dispatch records `outcome_unknown`, with no automatic retry and no transport switch; any replay needs a reconciliation read that identifies that exact write, or a person's decision. Tests cover a timeout after commit, a crash around dispatch and a duplicate delivery. Packages are reviewed and versioned. Local installs call the partner from the customer's runtime; hosted installs use the same contract with hosted credentials and egress controls. Checkout and any affiliate attribution stay outside runtime execution. Not estimated until the pilot ends.

The estimates add up to about 15 worker-days, 18 to 20 with OAuth, before any partner turnaround; treat them as provisional and budget review, credential work and sandbox delays separately.

**Custom APIs, with no spec at all.** The generator takes a third input besides an MCP server and an OpenAPI file: a hand-written mapping for any HTTP API. It is not a new kind of file: it is the same binding, only its parameters are written by hand instead of generated: the method and URL template, the parameters, where the credential reference goes (a header or query field), how to read each contract field from the response, and which status codes map to which typed outcomes. The generator checks it against the contract, produces the fixtures and quickstart from it, and the same HTTP runner executes it, so a custom mapping gets the same checks, receipts and partner ownership as a generated one. It stays declarative on purpose: no scripts or code in a mapping, so the runner can still guarantee what a call may touch.

## Binding and receipt, concretely

A binding is a small reviewed file, versioned like a contract; turning it on for a tenant is a setting in the store, not a code change. This is a sketch to argue with, not a final schema.

```yaml
binding: example.get_ticket
revision: 3
contract: ticket.get_ticket.v1
transport: mcp            # or: http
mcp:
  server: https://mcp.sandbox.partner.example/mcp
  tool: get_issue
  schema_fingerprint: sha256:<input + output schema, canonical JSON>
http:                      # used when transport: http
  spec: specs/partner-openapi-2026-11-20.yaml
  spec_sha256: <pinned file hash>
  operation: getIssue
mapping:                   # reviewed, never regenerated
  id: $.id
  url: $.html_url
  state: $.status          # mapped values listed below
  state_values: {open: open, in_progress: open, done: closed}
credential: tenant:{tenant_id}/partner/example   # a reference, resolved at call time
timeout_ms: 10000
retry: {reads: 2, writes: 0}
```

The schema fingerprint is a SHA-256 of the tool's input and output schema (MCP) or of the operation with its referenced components (OpenAPI), each as canonical JSON. Any change stops the call until a new revision is approved. A matching fingerprint does not prove the server behaves the same, so the runner also validates every response, and HTTP bindings get a live smoke test, since a pinned spec says what was reviewed, not what the server runs today.

| Receipt field | Holds |
| --- | --- |
| `correlation_id` | the request's id, carried end to end |
| `contract`, `binding`, `revision` | what was called and which reviewed binding drove it |
| `transport`, server or spec, tool or operation | where the call actually went |
| `schema_fingerprint` | the pinned fingerprint and whether it matched |
| `tenant` | who it ran for; never the credential |
| `outcome` | `success`, `not_found`, `unauthorized`, `timeout`, `invalid_response`, `schema_drift`, `outcome_unknown` |
| `latency_ms`, `attempts` | how long and how many tries |
| `result_digest` | a tenant-keyed hash of the normalized result, so two runs compare without storing the data; left out of receipts we share, since a plain hash of a guessable result can give it away |

A receipt never holds a credential, a raw partner response or personal data. The example receipt we hand partners is a redacted copy of a real sandbox run.

## Risks and open questions

- **Prose-only MCP tools.** If the pilot partner's tool returns text and no output schema, the reviewed mapping carries the whole load. Fallback: use their OpenAPI operation for the pilot and keep MCP for a partner with structured results.
- **Who runs the OAuth flow.** Hosted installs need a consent screen, token storage and refresh per tenant. Open: does the dashboard own it, or the partner's own connect page?
- **Schema churn.** Partners change tools without notice. The partner owns their binding, so a change on their side is theirs to fix: they rerun our generator and submit the new revision, and our checks (fingerprint, fixtures, cold-run) admit it with no work from us. Until they do, the pinned fingerprint stops the call safely and the receipt says why. We should measure how often it happens in the pilot.
- **Hand-written adapters still have a place.** The adapter guide and example teach a partner to write their own effect node. That stays the path for logic no binding can express; bindings become the default for plain reads.
- **Inbound and outbound MCP are different projects.** Exposing our nodes as an MCP server is separate work; this plan is us calling partners' MCP servers. They share the registry, not the code.
- **Open:** is a ticketing partner the right first partner, and can they give us a sandbox and a test account this month? Is a read-only ticket lookup something their users actually want from a workflow?
- **Open:** where do bindings live: in a bindings repository reviewed by pull request (my recommendation), or in the store like other settings?

## A2A bridge, after the pilot

Agent2Agent (A2A) fits the same design as a third transport, in both directions, and it is the test of whether the runner abstraction really holds.

- **Outbound, calling a partner's agent:** an A2A runner behind the same contract and binding. The binding pins the partner's Agent Card (its endpoint, skills, accepted input and output modes and auth schemes) by fingerprint, the way an MCP binding pins a tool. The differences the runner must handle: a call creates a task that may run for minutes, so it streams or polls to a final state under a deadline; an agent can stop in input-required or auth-required, which maps to a typed failure, never a silent wait; and results come back as artifacts. Same rule as MCP: use it only when the skill returns structured data parts; an agent that only answers in prose stays out, or goes through MCP or HTTP instead.
- **Inbound, our workflows as A2A agents:** publish an Agent Card for a workflow so other companies' agents can call it, the same way the separate MCP server work exposes our nodes. It reads the same registry and needs no new runtime path.
- **Receipts:** the A2A task id, its final state and the Agent Card fingerprint join the receipt, so a workflow that mixed an MCP call, an HTTP call and an A2A task still has one record of what actually ran.
- **When:** after step 4, once two transports are proven. It adds no new idea to the pilot, only a third runner, so it should cost about what the second runner did.

## Open-source catalog

Because the runner is generic, we can build bindings for popular open-source tools that already publish an MCP server or an OpenAPI spec without waiting for a partner. That seeds the marketplace and tests the generator on real, varied inputs.

- **Where the bindings live:** in our own public catalog, marked community-maintained, with a drift check that runs our generator against each tool's current spec on a schedule. A project's maintainers have no reason to host a file that only we read, so we do not ask them to.
- **What goes upstream:** a pull request only when it fixes something real our generator found and that helps every user of the project, for example an MCP tool that returns structured output and declares its output schema, or a wrong or missing field in their OpenAPI spec. Each one carries a short note saying it was found by our tooling and checked by a person.
- **How we send them:** read each project's contributing guide first and skip any that refuse generated contributions; one project as a pilot before any others; small, tested changes; and each pull request approved by us before it is opened, since it goes out in public under our name.
- **What it costs us:** for catalog bindings we are the owner, so the partner-owns-it model does not apply. Keep the catalog to read-only operations on tools with stable specs, and retire a binding the drift check breaks twice in a month.
- **First candidates:** pick three to five widely used tools with an official MCP server or a maintained OpenAPI spec and a free sandbox or local install, then choose by how many of our users would call them.

**Each catalog entry ships with a demo workflow, not just a binding.** A binding alone shows nothing; the same binding wired into a small workflow shows why anyone would use it. Because effects, orchestrators and reducers are all declared by contract, the demo is configuration too: an orchestrator calls two or three effects, and a reducer folds their results into one answer. Example: a release-readiness check where the orchestrator calls the CI-status effect from our adapter example and the ticket lookup in parallel, and the reducer returns ready or not ready with the reasons. Each demo has the same fixtures and receipts as the binding, so it doubles as the catalog entry's test. This rests on the runtime hot-loading contracts: a new binding, orchestrator or reducer contract goes live without a rebuild or a code change. Today's runtime has contract hot-loading behind an opt-in setting, proven so far for an HTTP handler, not for an orchestrator and reducer pair. So the first catalog entry is the proof: a clean install, two effect calls, the reducer's answer on success and on a partial failure, and a rollback, on the runtime lane we intend to use, before we promise configuration-only installs or add a second entry. Catalog checks for public submissions run with no credentials; live checks run on an approved revision in an isolated sandbox. When counting breaks for retirement, a real compatibility break counts, a sandbox outage does not, and the catalog lists which pinned versions still work.

## First move

Start step 1 now and ask the first partner for a sandbox this week; the thin slice and the generator start after our current launch, and the one-week turnaround below starts once the thin slice and the sandbox are both ready. Pick whichever partner can hand over a sandbox fastest. A ticketing partner fits the ticket lookup if they can supply one. The marketplace UI waits until a second partner proves the process repeats.

What we ask the first partner for:

- [ ] An MCP endpoint or an OpenAPI file for their ticket read
- [ ] A sandbox with a test account and one synthetic ticket
- [ ] A scoped read-only credential for that sandbox, sent through our store, never in chat
- [ ] One person who can confirm the mapping and the five expected cases

What we give back within a week of receiving them: a draft binding, a five-minute quickstart, a redacted example receipt, and our time to first verified receipt.

**The demo: an outside agent integrates a partner on its own.** The open-source Hermes agent, which already cold-ran our adapter example from its quickstart with every result checked against captured output, plays the partner's agent. It gets only the generator, the context pack and the quickstart, builds a binding for a real tool (an open-source catalog candidate, or the pilot partner's sandbox), wires it into the release-readiness demo workflow, and runs it until a verified receipt comes back. Every step it takes is checked against captured output, not against what the model says. It shows that a partner can go from nothing to a working, tested integration without us writing code, and how long that takes, which gives step 4 its measured time to first verified receipt.

**For open-source tools, the demo is their own hello world.** Each project's docs already have a first example with a known result. Hermes runs that same example through our binding and workflow, and the done-when is simple: our verified receipt matches the output their docs show. It uses an example the project's users already know, it needs no test data we invent, and the project's own docs are the oracle. A mismatch is either our bug or a real gap in their docs or spec, which is exactly the kind of fix worth sending upstream.

**Then Hermes uses what it built, over MCP.** Once our MCP server exposes the registry, every approved binding and demo workflow shows up as a tool any MCP client can call. Hermes connects as an ordinary MCP client and calls the integration it just built, for example the release-readiness check, as one tool. That closes the loop in one demo: an outside agent builds a partner integration with our generator, and the same agent, or any other, then uses it as a tool with a receipt for every call. It depends on the separate MCP server work, so it comes after that lands.
