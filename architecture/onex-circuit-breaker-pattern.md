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
- **`omnibase_infra`**: `MixinAsyncCircuitBreaker`, an asyncio mixin used by infrastructure clients such as the Kafka event bus.

## How it works

### In omnibase_core: `ModelCircuitBreaker`

```python
from omnibase_core.models.configuration.model_circuit_breaker import ModelCircuitBreaker
```

The methods are synchronous; none of them is a coroutine:

- `should_allow_request()` returns whether a call may go ahead, and moves an `open` circuit to `half_open` once `timeout_seconds` has passed.
- `record_success()`, `record_failure(correlation_id=None)` and `record_slow_call(duration_ms)` update the counters and the state.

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

#### How the core effect path uses it

`MixinEffectExecution` (`omnibase_core/mixins/mixin_effect_execution.py`), which `NodeEffect` composes, applies a breaker when the effect input sets `circuit_breaker_enabled=True` (field of `ModelEffectInput`, default `False`). It keeps one `ModelCircuitBreaker` per `operation_id`, created with `create_resilient()`. Before each attempt it asks `should_allow_request()`; if the circuit is open it raises a `ModelOnexError` with code `RESOURCE_UNAVAILABLE` and the message "Circuit breaker is open". After an attempt it records a success or a failure.

### In omnibase_infra: `MixinAsyncCircuitBreaker`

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

A guarded call looks like this:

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

### Choosing between them

- Inside a contract-driven effect node, set `circuit_breaker_enabled` on the effect input and let the core effect path manage the breakers.
- In an asynchronous infrastructure client, inherit `MixinAsyncCircuitBreaker`, configure it with `ModelCircuitBreakerConfig.from_env`, and handle `InfraUnavailableError` in callers.

## Where it lives

- `omnibase_core`: `omnibase_core.models.configuration.model_circuit_breaker` and the effect path in `omnibase_core/mixins/mixin_effect_execution.py`.
- `omnibase_infra`: `omnibase_infra.mixins` and `omnibase_infra.models.resilience`.

## Current limits

- **omnibase_core.** The circuit opens from `closed` only when `total_requests` has reached `minimum_request_threshold` and either `failure_count` has reached `failure_threshold` or the failure rate has reached `failure_rate_threshold`, which with the defaults means at least 10 calls in the window.
- **omnibase_infra.** The lock is an `asyncio.Lock`: it makes the mixin safe between coroutines on one event loop, not between threads.
