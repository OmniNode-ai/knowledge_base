---
type: guide
status: current
date: "2026-09-02"
title: "ONEX Error Handling Best Practices"
topics:
  - omnibase-core
  - error
  - handling
  - best
  - practices
refs: []
summary: "Sets error handling standards for the ONEX Four-Node Architecture across contract models, subcontracts, and node implementations. Covers error philosophy and categories, the centralized error code framework, recovery strategies, monitoring, and testing. For developers implementing or reviewing error handling in ONEX components."
---

<!-- Migrated from omnibase_core:docs/conventions/ERROR_HANDLING_BEST_PRACTICES.md on 2026-09-02 -->

# ONEX Error Handling Best Practices

This guide describes how errors are raised, classified, caught and tested in code built on `omnibase_core`, the Python core library of the ONEX node framework. Everything named here lives in the `omnibase_core` repository under `src/omnibase_core/`; module paths below are Python import paths.

The short version:

- Raise `ModelOnexError` (or a subclass) for errors that need an error code, a correlation ID, or will be serialized or logged, and for failures during node or workflow execution.
- Pick the code from `EnumCoreErrorCode` (or your own `EnumOnexErrorCode` subclass).
- Catch with the shared exception-group tuples from `omnibase_core.errors.exception_groups`, never swallow `asyncio.CancelledError`, and mark every intentional broad `except` with a comment marker.
- Use the decorators in `omnibase_core.decorators` to wrap unknown exceptions at a function boundary instead of writing the same `try`/`except` by hand.

## ModelOnexError

`ModelOnexError` is the base exception for ONEX errors. It is a plain `Exception` subclass that keeps its structured fields in an internal Pydantic model, so it can be raised like any exception and also serialized to a dict or JSON.

**Where it lives.** The class is defined in `omnibase_core.errors.model_onex_error`. The package `omnibase_core.errors` exports it (loaded lazily on first access), together with the alias `OnexError`, which is the same class. The older path `omnibase_core.models.errors.model_onex_error` is a re-export shim that still works; its docstring asks new code to import from `omnibase_core.errors.model_onex_error`.

```python
from omnibase_core.errors import ModelOnexError          # package export
from omnibase_core.errors.model_onex_error import ModelOnexError  # canonical module
```

### Constructor

From `src/omnibase_core/errors/model_onex_error.py`:

```python
class ModelOnexError(Exception):
    def __init__(
        self,
        message: str,
        error_code: EnumOnexErrorCode | str | None = None,
        status: EnumOnexStatus = EnumOnexStatus.ERROR,
        correlation_id: UUID | None = None,
        timestamp: datetime | None = None,
        **context: Any,
    ) -> None:
```

| Argument | Behaviour |
|---|---|
| `message` | Human-readable message; also passed to `Exception.__init__`. |
| `error_code` | An `EnumOnexErrorCode` member (for example `EnumCoreErrorCode.VALIDATION_ERROR`), a plain string, or `None`. Strings are not checked against any pattern. |
| `status` | An `EnumOnexStatus` (`SUCCESS`, `WARNING`, `ERROR`, `SKIPPED`, `FIXED`, `PARTIAL`, `INFO`, `UNKNOWN`); defaults to `ERROR`. |
| `correlation_id` | A `UUID`. When omitted, a new `uuid4()` is generated, so the property is never `None`. |
| `timestamp` | Defaults to `datetime.now(UTC)`. |
| `**context` | Any extra keyword arguments, kept as error context (see below). |

### Properties and methods

All fields are read-only properties: `message`, `error_code`, `status`, `correlation_id`, `timestamp` and `context`.

`context` returns a `TypedDictBasicErrorContext` (`omnibase_core.types.typed_dict_basic_error_context`). Seven keyword names are lifted to top-level keys when they are passed and not `None`: `file_path`, `line_number`, `column_number`, `function_name`, `module_name`, `stack_trace` and `rollback_errors`. Every other keyword argument goes into a nested dict under `additional_context`:

```python
err = ModelOnexError(
    "Config file unreadable",
    EnumCoreErrorCode.FILE_READ_ERROR,
    file_path="config.yaml",
    attempt=2,
)
err.context
# {"file_path": "config.yaml", "additional_context": {"attempt": 2}}
```

A keyword literally named `context` is not special: `ModelOnexError(..., context={"field": "x"})` produces `err.context["additional_context"]["context"] == {"field": "x"}`.

| Member | What it does |
|---|---|
| `str(err)` | `"[<code>] <message>"` when an error code is set (the enum's `.value` is used), otherwise just the message. |
| `with_correlation_id(message, correlation_id, error_code=None, status=..., timestamp=None, **context)` | Class method: build an error that continues an existing correlation ID. |
| `from_exception(exception, error_code=None, status=..., **context)` | Class method: builds an error whose message is `str(exception)`. It does not set `__cause__`; use `raise ... from exc` to keep the chain. |

### Typical use

```python
from uuid import UUID

from omnibase_core.enums import EnumCoreErrorCode
from omnibase_core.errors import ModelOnexError


def load_profile(path: str, correlation_id: UUID) -> str:
    try:
        with open(path) as fh:
            return fh.read()
    except FileNotFoundError as exc:
        raise ModelOnexError.with_correlation_id(
            f"Profile not found: {path}",
            correlation_id,
            EnumCoreErrorCode.FILE_NOT_FOUND,
            file_path=path,
        ) from exc
```

## Error codes

Two different code formats exist in `omnibase_core`, and they apply to different things.

### EnumCoreErrorCode: codes carried by ModelOnexError

`EnumOnexErrorCode` (`omnibase_core.enums.enum_onex_error_code`) is the base class for error-code enums. It is a string enum with the methods `get_component()`, `get_number()`, `get_description()` and `get_exit_code()`; a subclass implements the first three, and `get_exit_code()` defaults to the generic error exit code.

`EnumCoreErrorCode` (`omnibase_core.enums.enum_core_error_code`, also exported from `omnibase_core.enums` and `omnibase_core.errors`) is the shared set of codes. Its values follow `ONEX_<COMPONENT>_<NUMBER>_<DESCRIPTION>`, for example:

| Member | Value |
|---|---|
| `VALIDATION_ERROR` | `ONEX_CORE_006_VALIDATION_ERROR` |
| `INVALID_OPERATION` | `ONEX_CORE_008_INVALID_OPERATION` |
| `OPERATION_FAILED` | `ONEX_CORE_081_OPERATION_FAILED` |
| `RUNTIME_ERROR` | `ONEX_CORE_094_RUNTIME_ERROR` |
| `CONTRACT_VALIDATION_ERROR` | `ONEX_CORE_097_CONTRACT_VALIDATION_ERROR` |
| `ADAPTER_BINDING_ERROR` | `ONEX_CORE_271_ADAPTER_BINDING_ERROR` |

### ERROR_CODE_PATTERN: a separate, shorter format

`omnibase_core.constants.constants_error` defines a separate, shorter format, `CATEGORY_NNN`:

```python
ERROR_CODE_PATTERN_STRING: str = r"^[A-Z][A-Z0-9_]*_\d{1,4}$"
ERROR_CODE_PATTERN: re.Pattern[str] = re.compile(ERROR_CODE_PATTERN_STRING)
```

Both names are re-exported from `omnibase_core.constants`. Valid examples from the module: `AUTH_001`, `VALIDATION_123`, `NETWORK_TIMEOUT_001`, `SYSTEM_01`; invalid: `E001` (lint-style), `auth_001` (lowercase), `AUTH` (no numeric suffix).

It is not applied to `ModelOnexError.error_code`, and `EnumCoreErrorCode` values do not match it (they end in a name, not digits).

The full format rules are in [ONEX Error Code Standards](../reference/onex-error-code-standards.md).

## The RuntimeHostError family

`RuntimeHostError` (`omnibase_core.errors.error_runtime_host`) is the base for errors raised while hosting and running nodes. It subclasses `ModelOnexError`, adds an `operation` keyword (stored in the context and as the attribute `err.operation`), and defaults `error_code` to `EnumCoreErrorCode.RUNTIME_ERROR`:

```python
class RuntimeHostError(ModelOnexError):
    def __init__(
        self,
        message: str,
        error_code: EnumCoreErrorCode | str | None = None,
        status: EnumOnexStatus = EnumOnexStatus.ERROR,
        correlation_id: UUID | None = None,
        timestamp: datetime | None = None,
        operation: str | None = None,
        **context: Any,
    ) -> None:
```

The module docstring of `omnibase_core.errors.error_runtime` states the invariants for this family: every error carries a correlation ID, handler errors include `handler_type`, errors should include `operation` when applicable, and raw stack traces must not appear in error envelopes.

Every subclass below takes the same leading arguments (`message`, `error_code`, `status`, `correlation_id`, `timestamp`, `operation`, `**context`), adds the listed keywords, and uses the listed default code when `error_code` is not given. The extra keywords are copied into the context and kept as attributes.

| Class | Module | Extra keywords | Default code |
|---|---|---|---|
| `ContractValidationError` | `errors.error_contract_validation` | none | `CONTRACT_VALIDATION_ERROR` |
| `HandlerExecutionError` | `errors.error_handler_execution` | `handler_type: str` (required, second positional) | `HANDLER_EXECUTION_ERROR` |
| `EventBusError` | `errors.error_event_bus` | none | `EVENT_BUS_ERROR` |
| `InvalidOperationError` | `errors.error_invalid_operation` | none | `INVALID_OPERATION` |
| `AdapterBindingError` | `errors.exception_adapter_binding_error` | `adapter_type`, `contract_path` | `ADAPTER_BINDING_ERROR` |
| `PurityViolationError` | `errors.exception_purity_violation_error` | `node_id`, `violation_type` | `PURITY_VIOLATION_ERROR` |
| `NodeExecutionError` | `errors.exception_node_execution_error` | `node_id`, `execution_phase` | `NODE_EXECUTION_ERROR` |
| `UnsupportedCapabilityError` | `errors.exception_unsupported_capability_error` | `capability`, `node_type` | `UNSUPPORTED_CAPABILITY_ERROR` |

All of these are exported from `omnibase_core.errors`.

### Other error classes in the package

The `src/omnibase_core/errors/` directory holds further, more specialized classes. Not all of them derive from `ModelOnexError`: some subclass a built-in exception directly (for example `DuplicateYamlMappingKeyError(ValueError)` and `ExceptionFailFastError(Exception)`), so `except ModelOnexError` does not catch every class defined there.

## Catching exceptions: the shared groups

`omnibase_core.errors.exception_groups` defines tuples of exception types to use in `except` clauses instead of hand-written tuples. All eight are also exported from `omnibase_core.errors`. Members are listed alphabetically by class name, as in the source:

| Tuple | Members | Intended use (from the module comments) |
|---|---|---|
| `VALIDATION_ERRORS` | `TypeError`, `ValidationError`, `ValueError` | Validating input, configuration or transformed data |
| `PYDANTIC_MODEL_ERRORS` | `AttributeError`, `TypeError`, `ValidationError`, `ValueError` | `model_validate()`, `model_dump()`, model field access |
| `ATTRIBUTE_ACCESS_ERRORS` | `AttributeError`, `IndexError`, `KeyError`, `TypeError` | Dict keys, attributes, list indices |
| `YAML_PARSING_ERRORS` | `ValidationError`, `ValueError`, `yaml.YAMLError` (without the last when PyYAML is not installed) | Parsing YAML configuration or contracts |
| `JSON_PARSING_ERRORS` | `json.JSONDecodeError`, `TypeError`, `ValidationError`, `ValueError` | Parsing JSON data or API responses |
| `FILE_IO_ERRORS` | `FileNotFoundError`, `IOError`, `OSError`, `PermissionError` | File reads, writes and path checks |
| `NETWORK_ERRORS` | `ConnectionError`, `OSError`, `TimeoutError` | HTTP, socket and other remote calls |
| `ASYNC_ERRORS` | `asyncio.TimeoutError`, `RuntimeError` | Async task failures |

`ValidationError` is Pydantic's `pydantic.ValidationError`.

### Cancellation

`asyncio.CancelledError` is deliberately left out of every tuple, including `ASYNC_ERRORS`. The module states that it must be caught separately and re-raised so that task cancellation is honoured:

```python
try:
    await operation()
except asyncio.CancelledError:
    # clean up if needed
    raise  # always re-raise
except ASYNC_ERRORS as e:
    ...
```

### Comment markers for broad handlers

The `exception_groups` module docstring lists six comment markers for documenting the intent of a deliberately broad `except` block:

| Marker | Meaning |
|---|---|
| `# fallback-ok:` | Intentional catch-all for graceful degradation |
| `# catch-all-ok:` | Boundary handler that must not crash |
| `# cleanup-resilience-ok:` | Cleanup that must complete even on error |
| `# boundary-ok:` | API or system boundary handler |
| `# init-errors-ok:` | Initialization that provides defaults on failure |
| `# tool-resilience-ok:` | Tool or plugin that must not crash its host |

What is checked: in the `omnibase_core` repository's own pre-commit configuration, `scripts/validation/validate-exception-handling.py` rejects a bare `except:` or `except BaseException:` in `src/` without a nearby `# fallback-ok` comment, and an `except Exception:` with no logging, no control flow and no `# fallback-ok`; `scripts/validation/check_no_fallbacks.py` also accepts `# fallback-ok:` as an exemption. A related marker, `# error-ok: <reason>`, exempts a line from `scripts/validation/check_error_raising.py`, which flags raises of standard Python exceptions in `src/` (it allows `ValueError` and `AssertionError` inside Pydantic validator functions without a marker).

## Error-handling decorators

`omnibase_core.decorators.decorator_error_handling` provides three decorators, all exported from `omnibase_core.decorators`: `standard_error_handling(operation_name: str = "operation")`, `validation_error_handling(operation_name: str = "validation")` and `io_error_handling(operation_name: str = "I/O operation")`. Each returns a decorator typed `Callable[[Callable[P, R]], Callable[P, R]]`, so the wrapped function keeps its signature for type checkers, and each works on both sync and `async def` functions.

All three apply the same contract:

1. `GeneratorExit`, `KeyboardInterrupt`, `SystemExit` and `asyncio.CancelledError` are never caught; they propagate.
2. A `ModelOnexError` (or subclass) is re-raised unchanged.
3. Any other exception is wrapped in a new `ModelOnexError` with the message `f"{operation_name} failed: {e!s}"`, chained with `from e`, and with `original_error_type` (the class name) and `operation` (the `operation_name`) in its context.

For step 3, `standard_error_handling` uses `OPERATION_FAILED`.

Example from the `standard_error_handling` docstring:

```python
from omnibase_core.decorators import standard_error_handling

@standard_error_handling("Contract validation processing")
def process(self, input_state):
    # Just business logic - no try/catch needed
    return result
```

## Errors inside Pydantic validators

The `omnibase_core` contributor guide (`CLAUDE.md` in that repository, section "Error Handling") sets the current convention:

| Use case | Exception type |
|---|---|
| Standard Python validation at function boundaries | `ValueError` |
| Pydantic model validators | `ValueError` |
| ONEX-specific errors needing error codes | `ModelOnexError` |
| Errors that will be serialized or logged | `ModelOnexError` |
| Errors in node or workflow execution | `ModelOnexError` |

For example, the `error_code` validator in `models/context/model_error_metadata.py` raises `ValueError` with the comment `# error-ok: Pydantic field_validator requires ValueError`. Pydantic wraps such errors in `pydantic.ValidationError`, which `VALIDATION_ERRORS` and `PYDANTIC_MODEL_ERRORS` catch.

Some models instead raise `ModelOnexError` from their validators. Because `ModelOnexError` is not a `ValueError` or `AssertionError`, Pydantic does not wrap it: the caller receives the `ModelOnexError` itself, with its code and context. Two examples:

- `models/reducer/model_reducer_output.py`, the `processing_time_ms` validator of `ModelReducerOutput`:

  ```python
  @field_validator("processing_time_ms")
  @classmethod
  def validate_processing_time_ms(cls, v: float) -> float:
      if math.isnan(v):
          raise ModelOnexError(
              error_code=EnumCoreErrorCode.VALIDATION_ERROR,
              message="processing_time_ms cannot be NaN (not a number)",
              context={"value": str(v), "field": "processing_time_ms"},
          )
      ...
  ```

  Here `context=` is an ordinary keyword argument, so the dict ends up at `err.context["additional_context"]["context"]`.

- `models/contracts/model_effect_retry_config.py`, the `validate_max_delay_greater_than_base` model validator of `ModelEffectRetryConfig`, raises `ModelOnexError` with `EnumCoreErrorCode.VALIDATION_ERROR` when `max_delay_ms <= base_delay_ms`.

When you call a model, check which convention it uses before choosing what to catch. The decision record [ADR-0037](../adrs/ADR-0037-validator-error-handling-modelonexerror.md) describes the `ModelOnexError`-in-validators approach; it is marked deprecated in this knowledge base in favour of the `ValueError` convention above.

## Testing error handling

Use `pytest.raises` with the shipped classes and assert on the structured fields rather than the message text alone. A real test from `tests/unit/models/reducer/test_model_reducer_output.py` in `omnibase_core`:

```python
with pytest.raises(ModelOnexError) as exc_info:
    ModelReducerOutput[int](
        result=42,
        operation_id=uuid4(),
        reduction_type=EnumReductionType.FOLD,
        processing_time_ms=invalid_value,
        items_processed=5,
    )

error = exc_info.value
assert error.error_code == EnumCoreErrorCode.VALIDATION_ERROR
assert "processing_time_ms" in error.message
```

The same approach works for the runtime errors; a subclass is caught by `pytest.raises(ModelOnexError)` as well as by its own class:

```python
import pytest

from omnibase_core.enums import EnumCoreErrorCode
from omnibase_core.errors import ModelOnexError, NodeExecutionError


def test_node_execution_error_fields() -> None:
    with pytest.raises(ModelOnexError) as exc_info:
        raise NodeExecutionError(
            "Execution failed during compute phase",
            node_id="node-compute-abc",
            execution_phase="compute",
        )

    err = exc_info.value
    assert isinstance(err, NodeExecutionError)
    assert err.error_code == EnumCoreErrorCode.NODE_EXECUTION_ERROR
    assert err.node_id == "node-compute-abc"
    assert err.context["additional_context"]["execution_phase"] == "compute"
    assert err.correlation_id is not None
```

To test a function wrapped by `standard_error_handling`, raise an ordinary exception inside it and assert that a `ModelOnexError` with `EnumCoreErrorCode.OPERATION_FAILED` comes out, with the original exception as `__cause__`.

## Related pages

- [ONEX Error Code Standards](../reference/onex-error-code-standards.md)
- [ADR-0037: Validator Error Handling with ModelOnexError](../adrs/ADR-0037-validator-error-handling-modelonexerror.md)
- [Node building overview](onex-node-building-overview.md)
- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
