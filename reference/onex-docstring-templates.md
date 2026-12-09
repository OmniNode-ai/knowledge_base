---
type: reference
status: current
date: "2026-09-02"
title: "ONEX Contract Model Docstring Templates"
topics:
  - omnibase-core
  - docstring
  - templates
refs: []
summary: "Provides docstring templates for contract model classes, with required elements such as descriptions, attribute documentation, examples, raises sections, and validation rules in Google style. Includes separate templates for contract models, subcontracts, TypedDicts, and enums. For anyone writing or reviewing contract model documentation."
---

<!-- Migrated from omnibase_core:docs/conventions/DOCSTRING_TEMPLATES.md on 2026-09-02 -->

# ONEX Contract Model Docstring Conventions

This page describes how docstrings are written in `omnibase_core`, the core
Python package of the ONEX framework, for Pydantic models, contract models,
subcontracts, TypedDicts and enums. The style is Google-style: a one-line
summary, an optional longer description, then named sections such as
`Attributes:` and `Example:`. Every excerpt is copied from a real file and
trimmed (`...` marks some of the removed lines); paths are relative to `src/omnibase_core/`
in the `omnibase_core` repository.

## What enforces docstrings

No ruff rule or pre-commit hook checks that a docstring exists or has particular
sections, and no `--doctest-modules` option appears in `pyproject.toml`, so `>>>`
examples are not run by the test suite. (`ServiceProtocolAuditor` in
`services/service_protocol_auditor.py` has a `validate_documentation` method that
reports missing docstrings when its caller runs it; no hook or workflow that
calls it was found.) The conventions below are practice, not a gate. What the
repository does check:

| Check | Where | What it does to docstrings |
|---|---|---|
| ruff | `pyproject.toml`, `[tool.ruff.lint] select` | The `D` (pydocstyle) rules are not selected, so missing or malformed docstrings are not reported. |
| `check-ai-slop` hook | `.pre-commit-config.yaml`, rules in `src/omnibase_core/contracts/aislop_default_rules.yaml` | Scans the text inside docstrings. `rest_docstring` (ERROR) rejects reST field markers such as `:param`, `:type`, `:returns`, `:rtype`, `:raises`. `boilerplate_docstring` (WARNING) flags openers like "This module provides ...". `md_separator` (WARNING) flags runs of four or more `=`. The hook runs with `--strict`, which turns WARNING findings into a failing exit code. An `ai-slop-ok` marker on the `def`/`class` line, on the docstring's opening line or on the line above the definition suppresses the docstring findings. |
| `check-error-raising` hook | `.pre-commit-config.yaml`, `scripts/validation/check_error_raising.py` | Not a docstring check, but it decides which exceptions a `Raises:` section can name (see [Validators and `Raises:`](#validators-and-raises)). |

## Module docstrings

Source files in `omnibase_core` start with the two-line SPDX license header, a blank line,
then the module docstring. From `models/contracts/model_backup_config.py`:

```python
# SPDX-FileCopyrightText: 2025 OmniNode.ai Inc.
# SPDX-License-Identifier: MIT

"""
Backup Configuration Model.

Defines backup creation, storage, and rollback procedures
for safe side-effect operations with recovery capabilities.
"""
```

The first line is a short title; the paragraph after it says what the module
defines. Longer module docstrings use the same named sections as class
docstrings (`models/context/model_error_metadata.py` has `Note:`,
`Thread Safety:` and `See Also:` at module level). The header format is covered
in [ONEX file headers](onex-file-headers.md).

## Class docstrings

These section headings occur in class and method docstrings under `models/`:

| Section | Used for |
|---|---|
| `Attributes:` | One entry per public field. |
| `Example:` (sometimes `Examples:`) | `>>>` doctest-style usage. |
| `Thread Safety:` | Whether instances are safe to share, for example because the model is frozen. |
| `Raises:` | Exceptions a validator or method raises. |
| `See Also:` | Related modules and models. |
| `Note:` | A caveat the reader needs. |
| `Args:`, `Returns:` | Method and function docstrings. |

### A fully documented model

`ModelErrorMetadata` in `models/context/model_error_metadata.py` uses most of
the sections:

```python
class ModelErrorMetadata(BaseModel):
    """Metadata model for structured error metadata.

    Provides consistent error tracking across the system with support for
    correlation, retry logic, and categorization. ...

    Attributes:
        error_code: Structured error code following CATEGORY_NNN format
            (e.g., "AUTH_001", "VALIDATION_123"). Used for programmatic
            error handling and documentation references.
        ...
        is_retryable: Whether the error can be retried. Used by retry
            logic to determine if automatic retry should be attempted.

    Thread Safety:
        This model is frozen and immutable after creation.
        Safe for concurrent read access across threads.

    Example:
        >>> from omnibase_core.models.context import ModelErrorMetadata
        >>>
        >>> error_meta = ModelErrorMetadata(
        ...     error_code="AUTH_001",
        ...     error_category="auth",
        ...     correlation_id="req_abc123",
        ...     retry_count=0,
        ...     is_retryable=True,
        ... )
        >>> error_meta.should_retry(max_retries=3)
        True

    See Also:
        - :mod:`omnibase_core.constants.constants_error`: Centralized error code
          pattern (ERROR_CODE_PATTERN) used for validation. This is the single
          source of truth for the CATEGORY_NNN format.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", from_attributes=True)
```

### Attribute entries

An attribute entry is the field name, a colon and a description. The type is
not repeated in the entry; it lives in the annotation, and in these files each
field also carries a short `Field(description=...)`. Continuation lines are indented one
more level. From `models/fsm/model_fsm_transition_condition.py`:

```python
class ModelFSMTransitionCondition(BaseModel):
    """
    Condition specification for FSM state transitions.

    Defines condition types, expressions, and validation logic
    for determining valid state transitions.

    Attributes:
        condition_name: Unique identifier for the condition.
        condition_type: Type of condition (e.g., "expression", "custom").
        expression: 3-token expression in format "field operator value".
            Valid operators are the members of ``VALID_OPERATORS``.
        description: Optional human-readable explanation of the condition.
        version: Optional version of the condition declaration.
        required: If False, evaluation errors are treated as False result.
        error_message: Custom error message for validation failures.
        retry_count: Reserved for v1.1+ (parsed but not executed).
        timeout_ms: Reserved for v1.1+ (parsed but not executed).

    v1.0 Reserved Fields (parsed but NOT executed):
        - retry_count: Parsed, but condition retry NOT executed until v1.1
        - timeout_ms: Parsed, but condition timeout NOT executed until v1.1

    Setting these fields in v1.0 contracts will NOT change runtime behavior.
    """
```

The extra section here documents fields the model accepts but, according to the
docstring, the runtime does not act on yet. When a field is parsed but ignored,
say so in the docstring, because a contract author cannot tell from the schema alone.

## Contract models

Contract models are the Pydantic models under `models/contracts/` that a node
contract (the YAML file declaring a node's inputs, outputs and behaviour) is
validated into. Some, like this one, carry only a summary and a description,
with the per-field text in `Field(description=...)`. From
`models/contracts/model_backup_config.py` (trimmed; the class has six fields:
`enabled`, `backup_location`, `retention_days`, `compression_enabled`,
`verification_enabled` and `rollback_timeout_s`):

```python
class ModelBackupConfig(BaseModel):
    """
    Backup and rollback strategies.

    Defines backup creation, storage, and rollback procedures
    for safe side-effect operations with recovery capabilities.
    """

    enabled: bool = Field(default=True, description="Enable backup creation")

    backup_location: str = Field(
        default="./backups",
        description="Backup storage location",
    )
    ...

    model_config = ConfigDict(
        extra="ignore",
        use_enum_values=False,
        validate_assignment=True,
    )
```

## Subcontracts

Subcontracts are models under `models/contracts/subcontracts/` that a node
contract composes to add one capability (aggregation, a state machine, and so
on). This one's docstring says what the subcontract adds and that it is meant
for composition. From `models/contracts/subcontracts/model_aggregation_subcontract.py`:

```python
class ModelAggregationSubcontract(BaseModel):
    """
    Aggregation subcontract model for data aggregation functionality.

    Comprehensive aggregation subcontract providing aggregation functions,
    grouping strategies, windowing, and statistical computations.
    Designed for composition into node contracts requiring aggregation functionality.

    Strict typing is enforced: No Any types allowed in implementation.
    """

    # Interface version for code generation stability
    INTERFACE_VERSION: ClassVar[ModelSemVer] = ModelSemVer(major=1, minor=0, patch=0)

    # Model version for instance tracking
    version: ModelSemVer = Field(
        ...,  # REQUIRED - specify in contract
        description="Model version (MUST be provided in YAML contract)",
    )
```

## Validators and `Raises:`

The `check-error-raising` hook rejects `raise` of a built-in exception
(`ValueError`, `TypeError`, `RuntimeError` and others) in files under `src/`,
with two exceptions: `ValueError` and `AssertionError` raised inside a
function decorated with `@field_validator`, `@model_validator`, `@validator` or
`@root_validator`, and any raise with a `# error-ok: <reason>` comment on the
same line or the line above (`NotImplementedError` needs a `# stub-ok` comment).
Everything else is expected to raise `ModelOnexError`, defined
in `errors/model_onex_error.py` (also importable from
`models.errors.model_onex_error`), with an `EnumCoreErrorCode` from
`enums/enum_core_error_code.py`. The `Raises:` sections below name
`ModelOnexError` or, in a Pydantic validator, `ValueError`.

A validator raising `ModelOnexError`, from
`models/reducer/model_reducer_output.py` (trimmed):

```python
    @field_validator("processing_time_ms")
    @classmethod
    def validate_processing_time_ms(cls, v: float) -> float:
        """Validate processing_time_ms follows sentinel pattern and rejects special float values.

        Enforces that:
        1. Special float values (NaN, Inf, -Inf) are ALWAYS rejected
        ...

        Args:
            v: The processing time value to validate

        Returns:
            The validated processing time value

        Raises:
            ModelOnexError: If value is NaN, Inf, -Inf, or negative but not exactly -1.0
        """
        # Reject special float values first (NaN, Inf, -Inf)
        if math.isnan(v):
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.VALIDATION_ERROR,
                message="processing_time_ms cannot be NaN (not a number)",
                context={"value": str(v), "field": "processing_time_ms"},
            )
        ...
        return v
```

Another example is `validate_expression_format` in
`models/fsm/model_fsm_transition_condition.py`, which lists `ModelOnexError`
under `Raises:` for an expression that is not three tokens or uses an operator
outside `VALID_OPERATORS`.

A field validator raising `ValueError`, from
`models/context/model_error_metadata.py`. The hook would accept these raises
without a comment, because they sit in a `@field_validator`; the file adds
`# error-ok:` anyway to record why a built-in exception is used:

```python
    @field_validator("retry_count", mode="before")
    @classmethod
    def validate_retry_count_non_negative(cls, value: int | None) -> int | None:
        """Validate that retry_count is non-negative if provided.

        Args:
            value: The retry count value or None.

        Returns:
            The validated retry count unchanged, or None.

        Raises:
            ValueError: If retry_count is not an integer or is negative.
        """
        ...
        if value < 0:
            # error-ok: Pydantic field_validator requires ValueError
            raise ValueError(f"retry_count must be >= 0, got {value}")
        return value
```

## Enums

Enum classes get a class docstring, and each member gets its own docstring as
a string literal on the line after the member. From `enums/enum_node_kind.py`
(trimmed):

```python
@unique
class EnumNodeKind(UtilStrValueHelper, str, Enum):
    """
    High-level architectural classification for ONEX four-node architecture.

    Values: EFFECT (I/O), COMPUTE (transform), REDUCER (state), ORCHESTRATOR (workflow),
    RUNTIME_HOST (infrastructure). Data flows: EFFECT -> COMPUTE -> REDUCER -> ORCHESTRATOR.
    """

    # Core four-node architecture types
    EFFECT = "effect"
    """External interactions (I/O): API calls, database ops, file system, message queues."""

    COMPUTE = "compute"
    """Data processing & transformation: calculations, validations, data mapping."""

    ...
```

## TypedDicts

A TypedDict gets a class docstring like any other class, and a key gets an
inline comment where its type needs explaining. From
`types/typed_dict_performance_metric_data.py`, where the docstring is one line:

```python
class TypedDictPerformanceMetricData(TypedDict, total=False):
    """Strongly-typed dictionary for performance metric values."""

    name: str
    value: float  # All metrics can be represented as float
    unit: str
    category: str
```

## Summary

- Module docstring directly after the SPDX header and a blank line.
- Google-style sections, never reST field markers (`check-ai-slop` rejects them).
- `Attributes:` entries as `name: description`, without the type.
- `Thread Safety:` for frozen models; `Example:` with `>>>` lines.
- `ModelOnexError`, or `ValueError` inside a Pydantic validator, under `Raises:`.
- A docstring for each enum member, as in `EnumNodeKind`.

## Related pages

- [ONEX Pydantic best practices](../guides/onex-pydantic-best-practices.md)
- [ONEX error handling best practices](../guides/onex-error-handling-best-practices.md)
- [ONEX naming conventions](onex-naming-conventions.md)
- [ONEX file headers](onex-file-headers.md)
- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
