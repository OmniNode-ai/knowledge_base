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

A **handler** is the class that holds a node's logic. The node's contract (`contract.yaml`) names the handler; the runtime loads it, builds a typed request from the incoming message, calls it, and publishes what it returns. This page describes the handler's shape, how the runtime finds and calls it, what it may return, and how the shape is checked. For a step-by-step walk-through, see the [handler authoring guide](../guides/handler-authoring-guide.md).

## The shape

```python
class HandlerSomething:
    def handle(self, request: ModelSomethingInput) -> ModelSomethingOutput:
        ...
```

- **A class, with one entry point named `handle`.** It takes one typed request model and returns one typed response model. Both are Pydantic models named in the contract.
- **No envelope.** The handler does not receive, read or return the event envelope (`ModelEventEnvelope`). The runtime adapter owns it: it unwraps the message, validates the payload into the request model and calls `handle`, and the runtime publishes what comes back.
- **`async def handle` is allowed** when the handler awaits I/O. Both runtimes await a coroutine result.
- **Dependencies can come through the constructor**, so a test can pass its own, as `HandlerAndonStop` below does.

A real handler, from `omnimarket` (`src/omnimarket/nodes/node_andon_stop_reducer/handlers/handler_andon_stop.py`):

```python
class HandlerAndonStop:
    """``handle(ModelStopFoldRequest) -> ModelStopFoldResult`` through the contract's machine and config."""

    def __init__(
        self,
        *,
        fsm: ModelFSMSubcontract | None = None,
        config: ModelAndonStopConfig | None = None,
    ) -> None:
        ...

    def handle(self, request: ModelStopFoldRequest) -> ModelStopFoldResult:
        return fold_stop_event(request.stop, request.event, self._fsm, self._config)
```

## How the shape is checked

`omnibase_core` defines four rules in `src/omnibase_core/validation/contracts/handler_shape.validation.yaml`, applied by `ValidatorHandlerShape` (`omnibase_core.validation.validator_handler_shape`). All four are errors:

| Rule | What it rejects |
|---|---|
| `noncanonical_handle` | A `handle` that takes anything other than no parameter, keyword arguments, or one typed request. Extra positional values belong in the request model. |
| `module_function_handler` | A `handler_*.py` module made of bare public functions instead of a handler class. |
| `envelope_in_core` | A `Handler*` class in a `handler_*.py` file that references `ModelEventEnvelope`. |
| `mutating_public_method` | A public method other than `handle` (and `initialize`, `shutdown`, `close`) that mutates handler state. |

In `omnibase_core` the validator runs as the `canonical-handler-shape-ratchet` pre-commit hook over the Python files under its `nodes` directories. Not every repository runs the check as a gate.

## How the runtime finds the handler

The contract binds the handler in two blocks. The scaffold (`onex new node`) writes both:

```yaml
handler:
  module: ${handler_module}
  class: ${handler_class}
  input_model: ${package}.nodes.${node_name}.models.model_${node_name}_input.${input_class}

handler_routing:
  default_handler: ${handler_module}:${handler_class}
```

`handler_routing` (`ModelHandlerRoutingSubcontract`) can instead hold a `routing_strategy` and a list of `handlers` entries, each with a `handler` reference (`name`, `module`) and the key it is matched on: `operation`, `event_model` or `event_type`. The strategies are `operation_match` (route by an operation field), `payload_type_match` (route by the event model's class name) and `topic_pattern` (a glob pattern held in `event_type`, matched against the topic, first match wins). A compute node in `omnimarket` routes by operation:

```yaml
handler_routing:
  routing_strategy: operation_match
  handlers:
    - operation: adr_draft_generation
      handler:
        name: HandlerADRGeneration
        module: omnimarket.nodes.node_adr_draft_generation_compute.handlers.handler_adr_generation
```

Two runtimes call handlers:

- **The local runtime**, `RuntimeLocal` (`omnibase_core.runtime.runtime_local`), imports the class named in the contract and instantiates it, passing `state_root` and `event_bus` only if the constructor declares parameters with those names (and, for `event_bus`, only when the runtime has a bus). Before it calls the entry method it calls `initialize()` if the handler has one and does not already report itself initialized. The entry method is `handle`; only if there is none does the runtime fall back to `run_full_cycle`, `run` or `execute`.
- **The bus runtime** in `omnibase_infra` wires handlers from contracts in `src/omnibase_infra/runtime/auto_wiring/handler_wiring.py`. It reads the request type from the `handle` annotation; a handler declared that way receives a validated payload model and may be sync or async. Handlers that still declare an envelope-shaped signature keep receiving an envelope; that is the older shape.

## What a handler may return

The bus runtime turns the return value into a dispatch result:

- a typed model from a node whose contract `node_type` begins with `REDUCER` (in any case) becomes **projections**, unless the returned single model is one the contract's `published_events` declares as an event; a sequence of models from such a node becomes several projections;
- a typed model from any other node, including a COMPUTE node, becomes an **event**, and a sequence of models fans out into several events;
- a `ModelHandlerOutput` is taken apart into its events, intents and projections, and its `result` (a `ModelIntent` becomes an intent, any other model an event).

`ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`) is the dispatch layer's output wrapper. A canonical handler returns its own typed response model and does not need it. When one is constructed, its validator states what each archetype may produce:

| Archetype | events | intents | projections | result |
|---|---|---|---|---|
| ORCHESTRATOR | allowed | allowed | forbidden | forbidden |
| REDUCER | forbidden | forbidden | allowed | forbidden |
| EFFECT | allowed | forbidden | forbidden | forbidden |
| COMPUTE | forbidden | forbidden | forbidden | required |

A COMPUTE output without a result is rejected unless `allow_void_compute=True`, and a COMPUTE result must be JSON-ledger-safe: JSON primitives, lists and dictionaries with string keys, or a Pydantic model. When code does build a `ModelHandlerOutput`, it uses the per-archetype builders `for_orchestrator`, `for_reducer`, `for_effect`, `for_compute` and `for_void_compute`, each of which takes `input_envelope_id`, `correlation_id` and `handler_id`.

## Testing a handler

Because the handler is only `handle(request) -> response`, a unit test constructs a request model and calls the method. No bus, broker or envelope is needed. The `omnimarket` compute node `node_adr_draft_generation_compute` keeps its tests beside the node, in `tests/test_handler_adr_generation.py`, and they call `HandlerADRGeneration().handle(...)` with a `ModelADRGenerationRequest`.

## What you can rely on, and the current limits

- The `handle(self, request: ModelX) -> ModelY` shape is canonical, and new handlers must follow it.
- Not every handler on disk matches it yet. Some older handlers take the envelope, return `ModelHandlerOutput` directly, or use `execute` as the entry point; the runtimes still call them, and the migration is tracked as debt. Do not copy them.
- The output constraints in the table above are checked by the model's validator each time a `ModelHandlerOutput` is constructed. A handler that returns its own typed model is not checked against the table; the runtime classifies it as described above.

## Related

- [ONEX four-node architecture](onex-four-node-architecture.md)
- [Node class hierarchy](onex-node-class-hierarchy.md)
- [Repository map and runtime concepts](repository-map-and-runtime-concepts.md)
- [Canonical execution shapes](onex-canonical-execution-shapes.md)
- [Container types](onex-container-types.md)
- [Dependency injection](onex-dependency-injection.md)
- [Handler authoring guide](../guides/handler-authoring-guide.md)
- [Handler contracts](../guides/onex-handler-contracts.md)
