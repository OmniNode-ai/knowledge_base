---
type: architecture
status: accepted
date: "2026-09-02"
title: "Circuit Breaker Pattern for External Dependencies"
topics:
  - omnibase-core
  - circuit
  - breaker
  - pattern
refs: []
---

# Circuit Breaker Pattern for External Dependencies

## What a circuit breaker is for

A circuit breaker stops a component from calling a dependency that keeps failing. After enough failures it "opens" and rejects calls at once, without trying, so callers fail fast instead of piling up on timeouts. After a wait it lets a few trial calls through ("half-open"); if they succeed it "closes" and normal traffic resumes, and if one fails it opens again.

| State | Meaning |
|---|---|
| `closed` | Normal operation; calls pass and failures are counted. |
| `open` | Tripped; calls are rejected until the reset timeout has passed. |
| `half_open` | Testing recovery; a limited number of trial calls pass. Any failure reopens the circuit; enough successes close it. |

In ONEX a circuit breaker belongs where I/O happens: in effect handlers and in the infrastructure clients (event bus, database, HTTP) they use. Compute and reducer logic does no I/O and has nothing to protect.

There are two implementations, one in each base package, and they are not interchangeable:

- **`omnibase_core`**: `ModelCircuitBreaker`, a synchronous model that holds the state and counters. The core effect execution path uses it.
- **`omnibase_infra`**: `MixinAsyncCircuitBreaker`, an asyncio mixin used by infrastructure clients such as the Kafka event bus. It raises an error when the circuit is open and can publish its state changes as events.

Each has its own state enum with the same three values: `EnumCircuitBreakerState` in `omnibase_core.enums.enum_circuit_breaker_state` and `EnumCircuitState` in `omnibase_infra.enums`.

## In omnibase_core: `ModelCircuitBreaker`

```python
from omnibase_core.models.configuration.model_circuit_breaker import ModelCircuitBreaker
```

The model holds its configuration and its live state in one object. Configuration fields:

| Field | Default | Range | Meaning |
|---|---|---|---|
| `enabled` | `True` | | When `False`, every call is allowed and nothing is recorded. |
| `failure_threshold` | 5 | 1 to 100 | Failures in the window that open the circuit. |
| `success_threshold` | 3 | 1 to 20 | Half-open successes that close it. |
| `timeout_seconds` | 60 | 10 to 3600 | Time in `open` before moving to `half_open`. |
| `window_size_seconds` | 120 | 30 to 3600 | Counters reset when the last failure is older than this. |
| `half_open_max_requests` | 3 | 1 to 10 | Trial calls allowed while half-open. |
| `failure_rate_threshold` | 0.5 | 0.0 to 1.0 | Failure rate that also opens the circuit. |
| `minimum_request_threshold` | 10 | 1 to 1000 | Calls needed before the circuit can open at all. |
| `slow_call_duration_threshold_ms` | `None` | 100 to 60000 | When set, calls at least this slow count as failures. |

The live state is in `state` (default `closed`), `failure_count`, `success_count`, `total_requests`, `half_open_requests`, `last_failure_time` and `last_state_change`.

The circuit opens from `closed` only when `total_requests` has reached `minimum_request_threshold` and either `failure_count` has reached `failure_threshold` or the failure rate has reached `failure_rate_threshold`. With the defaults, that means at least 10 calls in the window.

The methods are synchronous; none of them is a coroutine:

- `should_allow_request()` returns whether a call may go ahead, and moves an `open` circuit to `half_open` once `timeout_seconds` has passed.
- `record_success()`, `record_failure(correlation_id=None)` and `record_slow_call(duration_ms)` update the counters and the state.
- `get_current_state()` returns the state's string value, or `"disabled"` when `enabled` is false; `get_failure_rate()` returns failures divided by requests; `is_open` is a property.
- `force_open()`, `force_close()`, `reset()` and `reset_state()` change the state by hand.

State-changing methods take an internal `threading.Lock`.

Three class methods give preset configurations, none of which takes arguments:

| Preset | `failure_threshold` | `success_threshold` | `window_size_seconds` | `failure_rate_threshold` | `minimum_request_threshold` |
|---|---|---|---|---|---|
| `create_fast_fail()` | 3 | 2 | 60 | 0.3 | 5 |
| `create_resilient()` | 10 | 5 | 300 | 0.6 | 20 |
| `create_disabled()` | `enabled=False` | | | | |

For the two enabled presets, `timeout_seconds` is read from the packaged resilience defaults, `ModelResilienceDefaults.load()` (`omnibase_core/models/configuration/model_resilience_defaults.py`).

A minimal use:

```python
breaker = ModelCircuitBreaker.create_fast_fail()

if breaker.should_allow_request():
    try:
        result = call_dependency()
        breaker.record_success()
    except Exception:
        breaker.record_failure()
        raise
```

`omnibase_core/protocols/compute/protocol_circuit_breaker.py` defines `ProtocolCircuitBreaker` (`is_open`, `failure_count`, `record_success`, `record_failure`, `reset`), which `ModelCircuitBreaker` has the members for, and an async twin, `ProtocolAsyncCircuitBreaker`.

### How the core effect path uses it

`MixinEffectExecution` (`omnibase_core/mixins/mixin_effect_execution.py`), which `NodeEffect` composes, applies a breaker when the effect input sets `circuit_breaker_enabled=True` (field of `ModelEffectInput`, default `False`). It keeps one `ModelCircuitBreaker` per `operation_id`, created with `create_resilient()`. Before each attempt it asks `should_allow_request()`; if the circuit is open it raises a `ModelOnexError` with code `RESOURCE_UNAVAILABLE` and the message "Circuit breaker is open". After an attempt it records a success or a failure.

The effect subcontract also has a circuit-breaker block, `ModelEffectCircuitBreaker` (`omnibase_core.models.contracts.subcontracts`), with `enabled` (default `False`), `failure_threshold` (5), `success_threshold` (2), `timeout_ms` (60000) and `half_open_requests` (3). It is used as the subcontract's `default_circuit_breaker` and as an optional per-operation `circuit_breaker`. In `NodeEffect` only the `enabled` flag of `default_circuit_breaker` takes effect: when it is true and the caller left `circuit_breaker_enabled` at its default, the input is switched to `circuit_breaker_enabled=True`, and the breaker then uses the `create_resilient()` settings. The thresholds in that block and any per-operation `circuit_breaker` block are parsed but not applied; `NodeEffect` emits a `UserWarning` the first time it sees a per-operation one.

## In omnibase_infra: `MixinAsyncCircuitBreaker`

```python
from omnibase_infra.mixins import MixinAsyncCircuitBreaker
```

Infrastructure clients inherit this mixin; `EventBusKafka` (`omnibase_infra/event_bus/event_bus_kafka.py`) is one. Its model is simpler than core's: it counts consecutive failures, and a success in `closed` state resets the count.

Set it up once in the constructor, either with arguments or from a config model:

```python
self._init_circuit_breaker(
    threshold=5,
    reset_timeout=60.0,
    service_name="kafka.production",
    transport_type=EnumInfraTransportType.KAFKA,
    half_open_successes=1,
    enable_active_recovery=True,
)
# or
self._init_circuit_breaker_from_config(config)  # a ModelCircuitBreakerConfig
```

Around each call, hold the mixin's lock while you use its methods; every circuit method requires it:

```python
async with self._circuit_breaker_lock:
    await self._check_circuit_breaker(operation="publish", correlation_id=correlation_id)
try:
    await self._kafka_producer.send(topic, key, value)
    async with self._circuit_breaker_lock:
        await self._reset_circuit_breaker()
except Exception:
    async with self._circuit_breaker_lock:
        await self._record_circuit_failure(operation="publish", correlation_id=correlation_id)
    raise
```

- `_check_circuit_breaker` raises `InfraUnavailableError` while the circuit is open, carrying the transport type, operation, service name, correlation id, `circuit_state="open"` and `retry_after_seconds`. Once the reset timeout has passed it moves the circuit to half-open and lets the call through.
- `_record_circuit_failure` opens the circuit when the failure count reaches `threshold`. A failure while half-open reopens it. Failures while already open do not extend the open period.
- `_reset_circuit_breaker` records a success. While half-open, the circuit closes after `half_open_successes` successes.
- With `enable_active_recovery=True` (the default), a background asyncio task moves an open circuit to half-open when the timeout expires, even if no caller checks it.
- `get_circuit_breaker_state()` returns the current state as a dictionary for introspection.

The lock is an `asyncio.Lock`: it makes the mixin safe between coroutines on one event loop, not between threads.

### Configuration from the environment

`ModelCircuitBreakerConfig` (`omnibase_infra.models.resilience`) has the fields `threshold` (default 5), `reset_timeout_seconds` (60.0), `service_name`, `transport_type`, `half_open_successes` (1, range 1 to 10) and `enable_active_recovery` (`True`). Its `from_env` class method reads two variables:

```python
config = ModelCircuitBreakerConfig.from_env(
    service_name="kafka.production",
    transport_type=EnumInfraTransportType.KAFKA,
    prefix="ONEX_CB",  # the default
)
```

| Variable | Default | Allowed range |
|---|---|---|
| `{prefix}_THRESHOLD`, by default `ONEX_CB_THRESHOLD` | 5 | 1 to 1000 |
| `{prefix}_RESET_TIMEOUT`, by default `ONEX_CB_RESET_TIMEOUT` | 60.0 seconds | 0 to 3600 |

A value that cannot be parsed as a number raises `ProtocolConfigurationError`. A number outside the allowed range is logged as a warning and the default is used instead, as the [soft-validation ADR](../reference/omnibase-infra-adr-soft-validation-env-parsing.md) describes. `service_name` and `transport_type` are never read from the environment.

### State-change events

`set_transition_callback(callback)` registers an async callback that receives `(service_name, new_state, previous_state, failure_count, threshold)` on every transition. It runs as a separate task, and its errors are logged and never reach the breaker. The runtime kernel (`omnibase_infra/runtime/service_kernel.py`) connects the Kafka event bus's callback to `CircuitBreakerEventPublisher`, which publishes a `ModelCircuitBreakerStateEvent` (`service_name`, `state`, `previous_state`, `failure_count`, `threshold`, `timestamp`, `correlation_id`) to the topic `onex.evt.omnibase-infra.circuit-breaker.v1`. A publish failure is logged and does not block the breaker.

## Choosing between them

- Inside a contract-driven effect node, set `circuit_breaker_enabled` on the effect input and let the core effect path manage the breakers.
- In an asynchronous infrastructure client, inherit `MixinAsyncCircuitBreaker`, configure it with `ModelCircuitBreakerConfig.from_env`, and handle `InfraUnavailableError` in callers.
- `MixinAsyncCircuitBreaker` has none of the protocol members above (its methods are the underscore-prefixed ones described in the previous section), so the two protocols do not give you one type that covers both implementations.

Neither `ModelCircuitBreaker` nor `MixinAsyncCircuitBreaker` wraps a call for you, retries, or backs off: you check, call and record yourself. Only the core effect path, described above, adds a retry loop around its breakers.
