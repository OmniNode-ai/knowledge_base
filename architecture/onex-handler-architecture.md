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

A **handler** is the class that holds a node's logic. The node's contract (`contract.yaml`) names the handler; the runtime loads it, builds a typed request from the incoming message, calls it, and publishes what it returns. This page describes the handler's shape, how the runtime finds and calls it, and how the shape is checked. For a step-by-step walk-through, see the [handler authoring guide](../guides/handler-authoring-guide.md).

## The shape

```python
class HandlerSomething:
    def handle(self, request: ModelSomethingInput) -> ModelSomethingOutput:
        ...
```

- **A class, with one entry point named `handle`.** It takes one typed request model and returns one typed response model. Both are Pydantic models named in the contract.
- **No envelope.** The handler does not receive, read or return the event envelope (`ModelEventEnvelope`).
- **`async def handle` is allowed** when the handler awaits I/O; the runtimes await a coroutine result.

The `handle(self, request: ModelX) -> ModelY` shape is canonical, and new handlers must follow it.

## How it works

1. **The contract binds the handler** in two blocks. The scaffold (`onex new node`) writes both:

   ```yaml
   handler:
     module: ${handler_module}
     class: ${handler_class}
     input_model: ${package}.nodes.${node_name}.models.model_${node_name}_input.${input_class}

   handler_routing:
     default_handler: ${handler_module}:${handler_class}
   ```

2. **The bus runtime wires the handler.** The bus runtime in `omnibase_infra` wires handlers from contracts in `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`. It reads the request type from the `handle` annotation; a handler declared that way receives a validated payload model and may be sync or async.
3. **The handler returns its own typed response model.** `ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`) is the dispatch layer's output wrapper. A canonical handler returns its own typed response model and does not need it. The bus runtime turns the return value into a dispatch result.

## How the shape is checked

`omnibase_core` defines four rules in `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`, applied by `ValidatorHandlerShape` (`omnibase_core.validation.validator_handler_shape`). All four are errors.

## Testing a handler

Because the handler is only `handle(request) -> response`, a unit test constructs a request model and calls the method. No bus, broker or envelope is needed. The `omnimarket` compute node `node_adr_draft_generation_compute` keeps its tests beside the node, in `tests/test_handler_adr_generation.py`, and they call `HandlerADRGeneration().handle(...)` with a `ModelADRGenerationRequest`.

## Where it lives

- The handler-shape rules: `omnibase_core`, `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`.
- The bus runtime's handler wiring: `omnibase_infra`, `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`.

## Current limits

- In `omnibase_infra`, handlers that still declare an envelope-shaped signature keep receiving an envelope; that is the older shape.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Container types](onex-container-types.md)
- [Dependency injection](onex-dependency-injection.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
- [Handler contracts](../guides/onex-handler-contracts.md)
