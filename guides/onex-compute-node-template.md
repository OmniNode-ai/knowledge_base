---
type: guide
status: current
date: "2026-09-02"
title: "COMPUTE Node Template"
topics:
  - omnibase-core
  - compute
  - node
  - template
refs: []
---

# COMPUTE Node Template

## Overview

A COMPUTE node is a pure transformation: it takes a typed request and returns a typed result, with no I/O and no side effects. The same input always produces the same output, which makes a compute node the easiest kind to test and to replay.

This template follows a real node, `node_adr_draft_generation_compute` in the public `omnimarket` repository (`src/omnimarket/nodes/node_adr_draft_generation_compute/`). It turns an extracted architecture decision into a Markdown decision-record draft, deterministically and without calling a model. The excerpts below are copied from it; replace its names with your own.

## When to use a compute node

Use one when the work is a function of its input alone: validation against rules, format conversion, parsing, rendering, scoring, an algorithm. If the work needs to read or write anything outside the process (a database, a file, the network, the clock), it is an EFFECT; if it needs to remember state between messages, it is a REDUCER.

## What a compute node may return

The dispatch engine checks every handler output against its node kind (`ModelHandlerOutput`, `src/omnibase_core/models/dispatch/model_handler_output.py`). For a compute node:

| Output field | Allowed? |
|---|---|
| `result` | Required |
| `events` | No |
| `intents` | No |
| `projections` | No |

A compute result must be "JSON-ledger-safe": JSON primitives, lists, string-keyed dicts, or a Pydantic model. A compute output with no result raises `ModelOnexError` unless it was built with `ModelHandlerOutput.for_void_compute`. `ModelHandlerOutput.for_compute(...)` has no `events`, `intents` or `projections` parameter, so passing one is a `TypeError`.

In the canonical handler shape the handler simply returns its result model; the node in this template does exactly that and never builds a `ModelHandlerOutput` itself.

## Start from the scaffold

`omnibase_core`'s command line creates the files for a new node inside a project:

```bash
onex new node adr-draft --type compute
```

It writes, under `src/<package>/nodes/adr_draft/`:

```text
__init__.py
contract.yaml
node_adr_draft_compute.py
handlers/__init__.py
handlers/handler_adr_draft.py
models/__init__.py
models/model_adr_draft_input.py
models/model_adr_draft_output.py
```

The generated handler is `handle(self, request: ModelAdrDraftInput) -> ModelAdrDraftOutput` and returns an empty output model, so the new node runs end to end before you edit it. The generated `node_adr_draft_compute.py` holds a class with one `compute` method that raises `NotImplementedError`; business logic goes in the handler. [Build Your First Node](omnibase-core-first-node.md) walks through this path, including `onex init` and `onex validate`.

The finished `omnimarket` node looks like this:

```text
node_adr_draft_generation_compute/
  __init__.py
  contract.yaml
  metadata.yaml
  handlers/__init__.py
  handlers/handler_adr_generation.py
  models/__init__.py
  models/model_decision_extraction.py
  models/model_generation_request.py
  models/model_generation_result.py
  tests/__init__.py
  tests/test_handler_adr_generation.py
```

## 1. The contract (`contract.yaml`)

The contract declares the node's identity, how the runtime finds its handler, its purity, and its topics. Versions are structured, not strings.

```yaml
name: node_adr_draft_generation_compute
contract_version: {major: 1, minor: 0, patch: 0}
node_type: compute
runtime_profiles: [main]
node_version: {major: 1, minor: 0, patch: 0}
description: >
  Deterministic ADR markdown renderer. Accepts a ModelDecisionExtraction and
  produces a fully-formed ADR draft with no LLM calls. Same input always
  produces identical output — required for extraction quality measurement.

handler_routing:
  routing_strategy: operation_match
  handlers:
    - operation: adr_draft_generation
      handler:
        name: HandlerADRGeneration
        module: omnimarket.nodes.node_adr_draft_generation_compute.handlers.handler_adr_generation

handler:
  module: omnimarket.nodes.node_adr_draft_generation_compute.handlers.handler_adr_generation
  class: HandlerADRGeneration
  input_model: omnimarket.nodes.node_adr_draft_generation_compute.models.model_generation_request.ModelADRGenerationRequest

descriptor:
  node_archetype: compute
  purity: pure
  idempotent: true
  timeout_ms: 5000

terminal_event: onex.evt.omnimarket.adr-draft-generation-completed.v1

event_bus:
  subscribe_topics:
    - onex.cmd.omnimarket.adr-draft-generation-start.v1
  publish_topics:
    - onex.evt.omnimarket.adr-draft-generation-completed.v1
```

The real file also has `inputs` and `outputs` sections describing the fields, `metadata.transport_type: kafka`, and `externally_consumed_topics`, which declares that the completion topic leaves the node graph here (no other node contract subscribes to it).

When you adapt it:

- `handler.input_model` is the dotted path to the request class; the scaffold also writes top-level `input_model` and `output_model` as dotted paths.
- `handler_routing` with `routing_strategy: operation_match` maps an operation name to the handler class. The scaffold instead writes a single `handler_routing.default_handler: "<module>:<Class>"`.
- Keep `purity: pure` and `idempotent: true`. The scaffold writes the same values for a compute node and writes `node_type: COMPUTE_GENERIC`, the `EnumNodeType` member, with the readable name in `descriptor.node_archetype`.

## 2. The models (`models/`)

Request and result are Pydantic models, frozen and closed to unknown fields:

```python
class ModelADRGenerationRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    extraction: ModelDecisionExtraction
    run_id: str = ""
    # ISO date (YYYY-MM-DD) for the ADR **Date** field. Derived from
    # extraction.provenance.timestamp when empty so output is fully
    # determined by inputs and never reads the wall clock.
    adr_date: str = ""
```

```python
class EnumGenerationStatus(StrEnum):
    OK = "ok"
    ERROR = "error"


class ModelADRGenerationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: EnumGenerationStatus
    extraction_id: str
    run_id: str
    markdown: str
    error: str | None = None
```

## 3. The handler (`handlers/`)

One class, one `handle` method, a typed request in and a typed result out:

```python
def _resolve_date(request: ModelADRGenerationRequest) -> str:
    if request.adr_date:
        return request.adr_date
    # Derive from provenance timestamp (ISO 8601 date prefix) so the output is
    # fully determined by the request fields and never reads the wall clock.
    ts = request.extraction.provenance.timestamp
    return ts[:10] if ts else ""


class HandlerADRGeneration:
    """Render ADR markdown from a ModelDecisionExtraction. Pure, deterministic, no I/O."""

    def handle(self, request: ModelADRGenerationRequest) -> ModelADRGenerationResult:
        ext = request.extraction
        lines: list[str] = []

        # Title + header fields
        lines.append(f"# ADR: {ext.title}")
        lines.append("")
        lines.append("**Status**: Proposed")
        lines.append(f"**Date**: {_resolve_date(request)}")
        ...
        return ModelADRGenerationResult(
            status=EnumGenerationStatus.OK,
            extraction_id=ext.extraction_id,
            run_id=request.run_id,
            markdown="\n".join(lines),
        )
```

Note how the handler stays deterministic: the date comes from the request (an explicit `adr_date`, or the extraction's own timestamp), never from `datetime.now()`. The handler does not import or return an event envelope; the shared runtime adapter owns the envelope, validates the incoming payload into the request model, and publishes the returned result.

## 4. Tests

Because the handler is a plain class with a typed method, a test builds a request and calls it, with no bus or runtime. From the node's own `tests/test_handler_adr_generation.py`:

```python
@pytest.mark.unit
class TestHandlerADRGenerationStructure:
    def test_result_status_ok(self) -> None:
        extraction = _make_extraction()
        request = ModelADRGenerationRequest(extraction=extraction, run_id="run-001")
        result = HandlerADRGeneration().handle(request)
        assert result.status == EnumGenerationStatus.OK

    # ...

    def test_markdown_has_iso_date_from_timestamp(self) -> None:
        # Date is derived from provenance.timestamp, not the wall clock.
        extraction = _make_extraction(timestamp="2026-05-08T10:00:00Z")
        request = ModelADRGenerationRequest(extraction=extraction)
        result = HandlerADRGeneration().handle(request)
        assert "**Date**: 2026-05-08" in result.markdown
```

`_make_extraction` is a helper in the same file that builds a `ModelDecisionExtraction` with defaults. The same file also pins determinism, which every compute node should test:

```python
@pytest.mark.unit
class TestHandlerADRGenerationDeterminism:
    def test_same_input_produces_identical_output(self) -> None:
        extraction = _make_extraction()
        request = ModelADRGenerationRequest(extraction=extraction, run_id="run-det")
        handler = HandlerADRGeneration()
        result_a = handler.handle(request)
        result_b = handler.handle(request)
        assert result_a.markdown == result_b.markdown
```

## Checklist

- [ ] The handler reads only its request: no files, network, database, environment or clock.
- [ ] Request and result models use `frozen=True, extra="forbid"`.
- [ ] `handle(self, request: ModelX) -> ModelY` is the only entry point, and it returns the result model.
- [ ] The contract says `node_archetype: compute`, `purity: pure`, `idempotent: true`, and names a `terminal_event`.
- [ ] Tests call `handle()` directly and check determinism.

## Current limits

- None of the five execution shapes targets a compute node, yet compute nodes, this one included, subscribe to a command topic in their contract. Treat the contract as the description of how a compute node is wired; see [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md).
- Contracts in the public repositories bind handlers in two ways: `handler_routing.handlers` with `operation_match`, as here, and a single `handler_routing.default_handler`, as the scaffold writes. Both forms are in use.

## Related documentation

- [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md)
- [Build Your First Node](omnibase-core-first-node.md)
- [Handler Authoring Guide](handler-authoring-guide.md)
- [ONEX Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)
- [ONEX Four-Node Architecture](../architecture/onex-four-node-architecture.md)
- [Node Purity Guarantees](../architecture/onex-node-purity-guarantees.md)
