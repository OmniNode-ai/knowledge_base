---
type: architecture
status: accepted
date: "2026-09-02"
title: "Handler Architecture"
topics:
  - omnibase-core
  - handler
  - architecture
refs: []
---

# Handler Architecture

A **handler** is the class that holds a node's logic. The node's contract (`contract.yaml`) names the handler; the runtime loads it, builds a typed request from the incoming message, calls it, and turns what it returns into events, intents or projections. This page describes the handler's shape, how the runtime finds and calls it, what it may return, and how the shape is checked. For a step-by-step walk-through, see the [handler authoring guide](../guides/handler-authoring-guide.md).

## The shape

```python
class HandlerSomething:
    def handle(self, request: ModelSomethingInput) -> ModelSomethingOutput:
        ...
```

- **A class, whose entry point is `handle`.** It takes one typed request model and returns one typed response model.
- **No envelope.** The handler does not receive, read or return the event envelope (`ModelEventEnvelope`). The runtime owns the envelope: it validates the payload into the request model and calls the handler with that model.
- **`async def handle` is allowed** when the handler awaits I/O; the runtimes await a coroutine result.
- **All of the node's logic lives here**, not in the node, which is a thin shell around the contract.

The `handle(self, request: ModelX) -> ModelY` shape is canonical, and new handlers must follow it. Some existing code does not yet follow this shape. Some existing nodes also do not yet keep all their logic in the handler; each of those exceptions is held by a ratchet, a check that lets the number of exceptions fall and never rise.

## How the runtime finds and calls the handler

The contract binds the handler in two blocks. The scaffold (`onex new node`) writes both:

```yaml
handler:
  module: ${handler_module}
  class: ${handler_class}
  input_model: ${package}.nodes.${node_name}.models.model_${node_name}_input.${input_class}

handler_routing:
  default_handler: ${handler_module}:${handler_class}
```

`handler_routing` can also hold a `routing_strategy` (`operation_match`, `payload_type_match` or `topic_pattern`) with a list of `handlers` entries.

Handlers are called by the local runtime and by the bus runtime:

- **The local runtime**, `RuntimeLocal` (`omnibase_core.runtime.runtime_local`), calls `handle`.
- **The bus runtime** in `omnibase_infra` wires handlers from contracts in `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`. It calls `handle_async` when the handler class declares one, and `handle` otherwise. A handler declared with a typed request receives a validated payload model and may be sync or async.

## What a handler may return

A canonical handler returns its own typed response model. The bus runtime turns the return value into a dispatch result:

- a typed model from a node whose contract `node_type` begins with `REDUCER` (in any case) and that declares no `state_io` block becomes **projections**, unless the returned model is one the contract's `published_events` declares as an event; a sequence of models from such a node becomes several projections;
- a typed model from any other node, a COMPUTE node included, becomes an **event**, and a sequence of models fans out into several events;
- a `ModelHandlerOutput` is taken apart into its events, intents and projections, and its `result` (a `ModelIntent` becomes an intent, any other model an event).

A handler's own typed response model therefore becomes events or projections, never intents. A handler that emits intents returns a `ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`), the dispatch layer's output wrapper. Its validator states what each archetype may produce, and checks it each time one is built:

| Archetype | events | intents | projections | result |
|---|---|---|---|---|
| ORCHESTRATOR | allowed | allowed | forbidden | forbidden |
| REDUCER | forbidden | forbidden | allowed | forbidden |
| EFFECT | allowed | forbidden | forbidden | forbidden |
| COMPUTE | forbidden | forbidden | forbidden | required |

A COMPUTE output without a result is rejected unless `allow_void_compute=True`. `ModelHandlerOutput` has per-archetype builders, `for_orchestrator`, `for_reducer`, `for_effect`, `for_compute` and `for_void_compute`, each of which takes `input_envelope_id` and `correlation_id`.

## How the shape is checked

`omnibase_core` defines four rules in `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`, applied by `ValidatorHandlerShape` (`omnibase_core.validation.validator_handler_shape`). All four are errors:

| Rule | What it requires |
|---|---|
| `noncanonical_handle` | A handler class's `handle` takes no parameter, keyword arguments, or one typed request. |
| `module_function_handler` | A handler module holds a handler class, not bare module functions. |
| `envelope_in_core` | A handler core never references the event envelope type; the shared runtime adapts it. |
| `mutating_public_method` | A public method other than `handle` (and `initialize`, `shutdown`, `close`) does not mutate handler state. |

## Testing a handler

A unit test constructs a request model and calls `handle`. No bus, broker or envelope is needed, and `handle` stays the test and standalone entry point even where a class also declares `handle_async`. The `omnimarket` compute node `node_adr_draft_generation_compute` keeps its tests beside the node, in `tests/test_handler_adr_generation.py`, and they call `HandlerADRGeneration().handle(...)` with a `ModelADRGenerationRequest`.

## Where it lives

- The handler-shape rules: `omnibase_core`, `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`.
- The output constraints (`ModelHandlerOutput`): `omnibase_core`, `src/omnibase_core/models/dispatch/model_handler_output.py`.
- The bus runtime's handler wiring: `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Container types](onex-container-types.md)
- [Dependency injection](onex-dependency-injection.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
- [Handler contracts](../guides/onex-handler-contracts.md)
