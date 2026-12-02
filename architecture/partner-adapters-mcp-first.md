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

**Who owns what.** We own the protocol: the contract, the two runners, the generator and the checks a binding must pass. The partner owns their binding: they generate it from their MCP server or OpenAPI file with our generator, keep it current when their side changes, and submit each revision. Our side changes only when the protocol does, which is what keeps this scalable as partners are added.

## The plan, filled in

Five steps, read-only until the pilot proves the process. Effort is worker-days of agent time with a person reviewing, assuming a partner sandbox is ready when that step starts.

1. **One contract and its fixtures.** `get_ticket(ticket_id) → {id, url, state}` as an effect contract, reusing the existing ticket contract fields where they fit. One synthetic ticket and five expected cases: found, not found, unauthorized, timeout, invalid response. Each failure is a typed failure outcome with a reason code; the workflow and fixtures name no partner. **Done when:** the workflow passes against a fake adapter, and every incomplete or malformed response lands on the failure outcome, proven by a test that fails if it lands as success. About 2 days.
2. **The shared MCP effect runner.** Built on the official MCP SDK, remote Streamable HTTP servers first, one approved tool. Discovery runs once at setup; the binding then pins server URL, tool name and schema fingerprint. A tool with no output schema needs an explicit, reviewed mapping and its own fixture, never a model's guess. Descriptions and results are data, never instructions. The credential is a tenant-scoped reference resolved at call time from the store. **Done when:** a sandbox lookup returns the expected ticket and receipt, and an unapproved tool, a mismatched tenant and a changed schema each stop the call before it is sent. About 5 days, plus the OAuth flow if the pilot partner needs one (3 to 5 more).
3. **The generator, OpenAPI first.** Input: a pinned spec and a reviewed operation mapping. Output: the HTTP binding, fixture scaffolding and a copy-paste quickstart, through one shared HTTP runner. The mapping lives apart from generated files so regeneration never overwrites it. Permissions and retry safety are never inferred from the spec. **Done when:** the same inputs produce byte-identical outputs twice, and one workflow passes against both an MCP and an HTTP binding with the same normalized result, each receipt naming its own transport, operation, binding revision, fingerprint and outcome. A mock may stand in for either side; it is called a live swap only once both pass against real sandboxes. About 5 days.
4. **Partner onboarding.** We ask for an MCP endpoint or an OpenAPI file, a sandbox, and one read operation users should try. We give them the generator: it reads their MCP server or OpenAPI file and produces a draft binding, fixtures and a five-minute quickstart. They fix the mapping, own the binding from then on, and submit each revision; we return a redacted receipt from the first verified run. The partner's agent may use our context pack (contract schema, the adapter guide, a worked example) to propose a mapping; only a mapping that passes our checks, with the pinned spec, drives the build. Every mapping error or missing example a partner reports becomes a regression fixture. An outside agent cold-runs each quickstart before it ships, as an independent agent did for our adapter example. **Done when:** a second partner validates a different read operation without us writing a new runner, and we record time to first verified receipt and every manual step. About 3 days of build, then elapsed time per partner.
5. **Writes and the marketplace, after the pilot.** Writes need explicit approval, narrow scopes, an idempotency key or a reconciliation read, and independent evidence of the outcome. A write that times out with no way to tell whether it landed records `outcome_unknown`, with no automatic retry and no transport switch. Packages are reviewed and versioned. Local installs call the partner from the customer's runtime; hosted installs use the same contract with hosted credentials and egress controls. Checkout and any affiliate attribution stay outside runtime execution. Not estimated until the pilot ends.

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

The schema fingerprint is a SHA-256 of the tool's input and output schema (MCP) or of the operation with its referenced components (OpenAPI), each as canonical JSON. Any change stops the call until someone reviews and bumps the revision.

| Receipt field | Holds |
| --- | --- |
| `correlation_id` | the request's id, carried end to end |
| `contract`, `binding`, `revision` | what was called and which reviewed binding drove it |
| `transport`, server or spec, tool or operation | where the call actually went |
| `schema_fingerprint` | the pinned fingerprint and whether it matched |
| `tenant` | who it ran for; never the credential |
| `outcome` | `success`, `not_found`, `unauthorized`, `timeout`, `invalid_response`, `schema_drift`, `outcome_unknown` |
| `latency_ms`, `attempts` | how long and how many tries |
| `result_digest` | a hash of the normalized result, so two runs compare without storing the data |

A receipt never holds a credential, a raw partner response or personal data. The example receipt we hand partners is a redacted copy of a real sandbox run.

## Risks and open questions

- **Prose-only MCP tools.** If the pilot partner's tool returns text and no output schema, the reviewed mapping carries the whole load. Fallback: use their OpenAPI operation for the pilot and keep MCP for a partner with structured results.
- **Who runs the OAuth flow.** Hosted installs need a consent screen, token storage and refresh per tenant. Open: does the dashboard own it, or the partner's own connect page?
- **Schema churn.** Partners change tools without notice. The partner owns their binding, so a change on their side is theirs to fix: they rerun our generator and submit the new revision, and our checks (fingerprint, fixtures, cold-run) admit it with no work from us. Until they do, the pinned fingerprint stops the call safely and the receipt says why. We should measure how often it happens in the pilot.
- **Hand-written adapters still have a place.** The adapter guide and example teach a partner to write their own effect node. That stays the path for logic no binding can express; bindings become the default for plain reads.
- **Inbound and outbound MCP are different projects.** Exposing our nodes as an MCP server is separate work; this plan is us calling partners' MCP servers. They share the registry, not the code.
- **Open:** is a ticketing partner the right first partner, and can they give us a sandbox and a test account this month? Is a read-only ticket lookup something their users actually want from a workflow?
- **Open:** where do bindings live: in a bindings repository reviewed by pull request (my recommendation), or in the store like other settings?

## Open-source catalog

Because the runner is generic, we can build bindings for popular open-source tools that already publish an MCP server or an OpenAPI spec without waiting for a partner. That seeds the marketplace and tests the generator on real, varied inputs.

- **Where the bindings live:** in our own public catalog, marked community-maintained, with a drift check that runs our generator against each tool's current spec on a schedule. A project's maintainers have no reason to host a file that only we read, so we do not ask them to.
- **What goes upstream:** a pull request only when it fixes something real our generator found and that helps every user of the project, for example an MCP tool that returns structured output and declares its output schema, or a wrong or missing field in their OpenAPI spec. Each one carries a short note saying it was found by our tooling and checked by a person.
- **How we send them:** read each project's contributing guide first and skip any that refuse generated contributions; one project as a pilot before any others; small, tested changes; and each pull request approved by us before it is opened, since it goes out in public under our name.
- **What it costs us:** for catalog bindings we are the owner, so the partner-owns-it model does not apply. Keep the catalog to read-only operations on tools with stable specs, and retire a binding the drift check breaks twice in a month.
- **First candidates:** pick three to five widely used tools with an official MCP server or a maintained OpenAPI spec and a free sandbox or local install, then choose by how many of our users would call them.

**Each catalog entry ships with a demo workflow, not just a binding.** A binding alone shows nothing; the same binding wired into a small workflow shows why anyone would use it. Because effects, orchestrators and reducers are all declared by contract, the demo is configuration too: an orchestrator calls two or three effects, and a reducer folds their results into one answer. Example: a release-readiness check where the orchestrator calls the CI-status effect from our adapter example and the ticket lookup in parallel, and the reducer returns ready or not ready with the reasons. Each demo has the same fixtures and receipts as the binding, so it doubles as the catalog entry's test. This rests on the runtime hot-loading contracts: a new binding, orchestrator or reducer contract goes live without a rebuild or a code change. To confirm before we promise it: that today's runtime does this for an orchestrator and reducer pair, or which small piece is still missing.

## First move

Start step 1 now and ask the first partner for a sandbox this week; steps 2 and 3 start after our current launch. Pick whichever partner can hand over a sandbox fastest. A ticketing partner fits the ticket lookup if they can supply one. The marketplace UI waits until a second partner proves the process repeats.

What we ask the first partner for:

- [ ] An MCP endpoint or an OpenAPI file for their ticket read
- [ ] A sandbox with a test account and one synthetic ticket
- [ ] A scoped read-only credential for that sandbox, sent through our store, never in chat
- [ ] One person who can confirm the mapping and the five expected cases

What we give back within a week of receiving them: a draft binding, a five-minute quickstart, a redacted example receipt, and our time to first verified receipt.
