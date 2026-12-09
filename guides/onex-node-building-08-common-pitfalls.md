---
type: guide
status: current
date: "2026-09-02"
title: "Common Pitfalls - What to Avoid When Building Nodes"
topics:
  - omnibase-core
  - node
  - building
  - common
  - pitfalls
refs: []
---

# Common Pitfalls - What to Avoid When Building Nodes

The mistakes below are the ones that most often make an ONEX node wrong, slow or hard to test. Each says what goes wrong and what to do instead. The fixes all come back to the same shape: a contract, a handler with one `handle(self, request: ModelX) -> ModelY` method, and frozen, `extra="forbid"` models, as built in the [node tutorials](onex-node-building-03-compute-node-tutorial.md) and the [Handler Authoring Guide](handler-authoring-guide.md).

Where `onex validate` catches a mistake, the message it prints is quoted. Where it does not, the pitfall says so: those are caught only by review and tests.

## Architecture pitfalls

### 1. Putting logic in the node class

The node class is a stub the scaffold writes. Logic added to it is invisible to the runtime, which resolves the handler named in the contract and calls `handle()`.

**Do instead**: put all logic in the handler class, and leave the node class as scaffolded. Keep `handler` and `handler_routing.default_handler` in the contract pointing at the same handler class.

### 2. Mixing node kinds

A COMPUTE handler that writes a file, a REDUCER that calls an API, or an ORCHESTRATOR that copies data itself. Each breaks a promise the contract makes: `purity: pure` for compute and reducer means the same input always gives the same output and nothing outside changes.

**Do instead**: split the work. I/O goes into an EFFECT node. A reducer that decides something should happen returns an intent (a `ModelIntent` with a typed payload from `omnibase_core.models.reducer.payloads`) for an EFFECT node to carry out. An orchestrator returns the work for other nodes and does none of it. See [Pattern 5](onex-node-building-07-patterns-catalog.md#pattern-5-order-state-machine) and [Pattern 8](onex-node-building-07-patterns-catalog.md#pattern-8-fan-out).

### 3. Writing a node handler in the dispatch-engine shape

A handler that takes an event envelope, reads ids out of it, or builds a `ModelHandlerOutput` itself has the interface of a dispatch-engine message handler (`ProtocolMessageHandler`), not of a node handler. Naming the method `execute` or `process` is a related mistake: `onex validate` reports the name:

```text
  [PASS] patterns
       Issues: 1
         - src/pitfalls/nodes/price_check/handlers/handler_price_check.py: Line 28: Function name 'execute' is too generic - use specific domain terminology
```

The check passes with an issue listed, and plain `onex validate` does not list the issues at all: run `onex --verbose validate .` and read them, not only the verdict. `onex validate --strict` makes the `patterns` check fail on them.

**Do instead**: one method, `handle(self, request: ModelX) -> ModelY`, no envelope in the arguments, body or return value.

### 4. Calling other nodes directly

A handler that imports another node's handler and calls it, or reaches into another node's state, ties the two together: neither can be deployed, replaced or tested alone.

**Do instead**: nodes talk through the topics declared in their contracts. A dependency that is a service rather than a node (a database client, an HTTP client) is a constructor argument typed by a protocol, as in [Pattern 3](onex-node-building-07-patterns-catalog.md#pattern-3-storage-behind-an-injected-protocol). Where code resolves services from the DI container, `ModelONEXContainer.get_service` takes the protocol class, not a string:

```python
service = container.get_service(ProtocolUserRepository)
```

### 5. Confusing `ModelContainer` with `ModelONEXContainer`

`ModelContainer` (`omnibase_core.models.core.model_container`) is a generic value wrapper. `ModelONEXContainer` (`omnibase_core.models.container.model_onex_container`) is the dependency-injection container that the node base classes take in their constructor. They are not interchangeable.

### 6. Two models in one file

`onex validate` allows one model class per file and fails the architecture check otherwise:

```text
  [FAIL] architecture
       Issues: 1
         - src/pitfalls/nodes/price_check/models/model_price_check_input.py: 2 models in one file: ModelPriceCheckInput, ModelExtra
```

**Do instead**: one `model_*.py` file per class in the node's `models/` package.

## Model pitfalls

### 1. Leaving out `extra="forbid"`

Pydantic's default ignores unknown fields, so a typo in a request field name is silently dropped and the handler sees the default. `onex validate` does not catch a model without `extra="forbid"`.

**Do instead**: `model_config = ConfigDict(frozen=True, extra="forbid")` on every request, response and state model, as the scaffold's models start.

### 2. Identifiers typed as `str`

`onex validate` lists a field named `*_id` typed `str`:

```text
         - src/pitfalls/nodes/price_check_two/models/model_price_check_two_input.py: Line 20: Field 'order_id' should use UUID type instead of str
```

**Do instead**: type identifiers as `UUID`.

### 3. Dicts where a typed payload is required

`ModelIntent.payload` must implement `ProtocolIntentPayload`, and `ModelAction.payload` must implement `ProtocolActionPayload`. A plain `dict` is rejected.

**Do instead**: use a payload class: `ModelPayloadLogEvent`, `ModelPayloadNotify`, `ModelPayloadExtension` and the others in `omnibase_core.models.reducer.payloads` for intents; `ModelDataActionPayload` and the others in `omnibase_core.models.orchestrator.payloads` for actions.

## Error handling pitfalls

### 1. Swallowing exceptions

```python
# BAD: the caller sees an empty result and never learns the write failed
try:
    self._repository.upsert_user(request.user_id, request.email)
except Exception:
    return ModelUserStoreOutput(user_id=request.user_id, created=False)
```

**Do instead**: catch the specific exception at the boundary and raise `ModelOnexError` with an `EnumCoreErrorCode`, chaining the original:

```python
try:
    created = self._repository.upsert_user(request.user_id, request.email)
except ConnectionError as exc:
    raise ModelOnexError(
        error_code=EnumCoreErrorCode.DATABASE_OPERATION_ERROR,
        message="could not store the user",
        context={"user_id": str(request.user_id)},
    ) from exc
```

Import `ModelOnexError` from `omnibase_core.errors.model_onex_error` and `EnumCoreErrorCode` from `omnibase_core.enums.enum_core_error_code`.

### 2. Generic error messages

"An error occurred" tells nobody anything. Name the operation and the thing it was operating on, and choose the most specific code (`FILE_NOT_FOUND`, `FILE_WRITE_ERROR`, `DIRECTORY_NOT_FOUND`, `TIMEOUT`, `VALIDATION_ERROR`). The error's string form starts with the code, for example `[ONEX_CORE_006_VALIDATION_ERROR] transition not allowed`. Never put secrets, connection strings or raw user input in a message. The [Error Handling Best Practices](onex-error-handling-best-practices.md) page has more.

### 3. Turning cancellation into an error

Catching `asyncio.CancelledError` and re-raising it as `ModelOnexError` stops a cancelled task from stopping. Let cancellation propagate. `except Exception` does not catch it; an explicit `except asyncio.CancelledError` or a bare `except:` does.

## Performance pitfalls

### 1. Blocking calls in an async handler

`async def handle` is allowed when the handler awaits I/O. A blocking call inside it (`time.sleep`, a synchronous HTTP client, a large synchronous file read) stalls every other task on the event loop.

**Do instead**: use an async client, or move the blocking call off the loop with `await asyncio.to_thread(...)`. If the handler has nothing to await, make it a plain `def handle`.

### 2. State that grows on the handler

A cache or result list kept on a handler instance grows without bound and makes the handler's output depend on what it handled before. That breaks purity for compute and reducer handlers and makes every handler harder to test.

**Do instead**: handlers hold only their injected dependencies. Reducer state travels in the request and response ([Pattern 6](onex-node-building-07-patterns-catalog.md#pattern-6-metrics-aggregation)). If a cache is worth having, it belongs behind a protocol in an EFFECT node or at the caller.

## Threading pitfalls

### Sharing node instances across threads

The node base classes are not thread-safe. `NodeReducer` and `NodeOrchestrator` keep FSM and workflow state on the instance, and concurrent use corrupts it. With `ONEX_DEBUG_THREAD_SAFETY=1` in the environment when the process starts, a `NodeEffect` used from a thread other than the one that created it raises `ModelOnexError` with `THREAD_SAFETY_VIOLATION`.

**Do instead**: one instance per thread or per request, or an external lock around a shared instance. Share data between threads through immutable snapshots, not live instances. See [Threading](onex-threading.md).

## Testing pitfalls

### 1. Testing only the happy path

Every `raise ModelOnexError` in a handler deserves a test that triggers it and asserts on `error_code`. Every model constraint (`min_length`, `gt`, a `Literal`) deserves one test that it rejects bad input with `pydantic.ValidationError`.

### 2. Reaching real services from unit tests

A handler that builds its own database or HTTP client cannot be tested without one.

**Do instead**: inject the client through the constructor and pass a fake that implements the protocol's methods ([testing patterns](onex-node-building-07-patterns-catalog.md#testing-patterns)). Point file-writing handlers at pytest's `tmp_path` through a constructor argument such as `state_root`.

### 3. Forgetting that `async def handle` needs an async test

Calling an async handler from a plain `def test_...` returns a coroutine instead of a response, and the handler body never runs. Write the test as `async def` with an async test plugin, or keep handlers synchronous when they have nothing to await.

## Configuration pitfalls

### 1. Hard-coded topics and settings

A topic string in Python code goes stale when the contract changes and hides the node's real wiring. `onex validate` does not catch it.

**Do instead**: declare topics in the contract's `event_bus` block, in the `onex.<kind>.<service>.<event>.v<N>` form with no environment prefix ([Topic names](onex-node-building-07-patterns-catalog.md#topic-names)). Pass settings a handler needs, such as a timeout or a location, as constructor arguments with defaults, as `HandlerPaymentCharge(gateway, timeout_s=10.0)` does.

### 2. Unvalidated configuration

A setting read as a bare string and used later fails far from its cause.

**Do instead**: give constructor arguments types, check them in `__init__`, and raise `ModelOnexError` with `CONFIGURATION_ERROR` when they are unusable.

## Summary

- Logic lives in the handler; the node class stays a stub.
- One node kind per node: I/O only in EFFECT nodes, intents from reducers, work lists from orchestrators.
- `handle(self, request: ModelX) -> ModelY`, no envelope.
- Frozen, `extra="forbid"` models, one per file, identifiers typed `UUID`, typed payloads instead of dicts.
- `ModelOnexError` with a specific code and the original exception chained; cancellation propagates.
- Dependencies through the constructor; fakes in tests.
- Topics in the contract; read every issue `onex validate` lists.

## Related documentation

- [Patterns Catalog](onex-node-building-07-patterns-catalog.md)
- [Handler Authoring Guide](handler-authoring-guide.md)
- [Error Handling Best Practices](onex-error-handling-best-practices.md)
- [Threading](onex-threading.md)
- [Node Class Hierarchy](../architecture/onex-node-class-hierarchy.md)
