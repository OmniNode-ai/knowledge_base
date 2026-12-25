---
type: guide
status: current
date: "2026-09-02"
title: "Patterns Catalog -- Common ONEX Node Patterns"
topics:
  - omnibase-core
  - node
  - building
  - patterns
  - catalog
refs: []
summary: "A catalog of handler-based patterns for building ONEX nodes, where each pattern pairs a YAML contract, a thin node shell, and a handler class holding the business logic. Organized by COMPUTE, EFFECT, REDUCER, and ORCHESTRATOR patterns, plus testing patterns. For developers implementing nodes against the four-node architecture invariants."
---

# Patterns Catalog -- Common ONEX Node Patterns

This catalog collects the patterns that come up again and again when building ONEX nodes, grouped by node kind.

The [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md) builds a complete node step by step; this page assumes you have read it. The [EFFECT](onex-node-building-04-effect-node-tutorial.md), [REDUCER](onex-node-building-05-reducer-node-tutorial.md) and [ORCHESTRATOR](onex-node-building-06-orchestrator-node-tutorial.md) pages explain the other three kinds.

What each kind may do:

| Kind | Purity | Does |
|------|--------|------|
| COMPUTE | pure | Transforms its request into a response. No I/O. |
| EFFECT | impure | Performs I/O and reports what happened. |
| REDUCER | pure | Folds an event into state; describes side effects as intents. No I/O. |

---

## COMPUTE patterns

### Pattern 1: Data validation

Business rules over a record whose shape Pydantic has already checked. The handler collects every failed rule instead of stopping at the first, so a caller can fix them all at once.

**File**: `models/model_record_validator_input.py`

```python
"""Input model for record-validator."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelRecordValidatorInput"]


class ModelRecordValidatorInput(BaseModel):
    """A sign-up record as received, before business checks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    username: str = Field(description="Requested user name as entered")
    age: int = Field(description="Age in years as entered")
    country: str = Field(description="ISO country code as entered")
```

**File**: `models/model_record_validator_output.py`

```python
"""Output model for record-validator."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelRecordValidatorOutput"]


class ModelRecordValidatorOutput(BaseModel):
    """The verdict and every rule that failed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    is_valid: bool
    errors: list[str] = Field(default_factory=list)
```

**File**: `handlers/handler_record_validator.py`

```python
"""Handler for record-validator: business rules over a sign-up record."""

from __future__ import annotations

import re

from shop.nodes.record_validator.models.model_record_validator_input import (
    ModelRecordValidatorInput,
)
from shop.nodes.record_validator.models.model_record_validator_output import (
    ModelRecordValidatorOutput,
)

__all__ = ["HandlerRecordValidator"]

_USERNAME = re.compile(r"^[a-z][a-z0-9_]{2,31}$")
_SUPPORTED_COUNTRIES = frozenset({"DE", "FR", "GB", "US"})


class HandlerRecordValidator:
    """Pure: collects every failed rule instead of stopping at the first."""

    def handle(self, request: ModelRecordValidatorInput) -> ModelRecordValidatorOutput:
        errors: list[str] = []
        if not _USERNAME.match(request.username):
            errors.append("username: 3-32 lower-case letters, digits or _")
        if not 18 <= request.age <= 130:
            errors.append("age: must be between 18 and 130")
        if request.country.upper() not in _SUPPORTED_COUNTRIES:
            errors.append(f"country: {request.country} is not supported")
        return ModelRecordValidatorOutput(is_valid=not errors, errors=errors)
```

Use the model for shape (types, required fields, ranges a field can carry on its own) and the handler for rules that combine fields or depend on reference data. A rule that rejects the request outright, rather than reporting it, raises `ModelOnexError` with `VALIDATION_ERROR`.

### Pattern 2: Data transformation

A pure mapping from one model to another: a request goes in, a computed response comes out, nothing is stored. The price calculator in the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md) is the worked example: lookup tables are module constants, the instance holds nothing, and two calls with the same request return equal responses. Do not add a cache to a compute handler; a cache is state. Cache at the caller or in an EFFECT node.

---

## ORCHESTRATOR patterns

### Pattern 6: Fan-out

One request in, many units of work out: the orchestrator's handler discovers what has to be done and returns one request per item for another node. omnibase_core's `node_compliance_orchestrator` does this for contract checks. The handler decides; it performs none of the work it hands out.

---

## Contract patterns

### Several operations in one node

A node with more than one operation lists a handler per operation under `handler_routing` with `routing_strategy: operation_match`. This excerpt is from omnimarket's `node_ab_compare_reducer/contract.yaml`:

```yaml
handler_routing:
  routing_strategy: operation_match
  handlers:
    - operation: ab_compare
      handler:
        name: HandlerAbCompareReducer
        module: omnimarket.nodes.node_ab_compare_reducer.handlers.handler_ab_compare_reducer
```

### Topic names

Topics are declared in the contract's `event_bus` block, never hard-coded. The canonical form is

```text
onex.<kind>.<service>.<event>[.<more>].v<N>
```

where `<kind>` is `cmd`, `evt`, `dlq`, `snapshot` or `intent`, for example `onex.cmd.shop.order_state-requested.v1` and `onex.evt.shop.order_state-completed.v1` as the scaffold writes them. There is no environment prefix.

---

## Testing patterns

Handlers are ordinary classes: build a request, call `handle()`, assert on the response.

### Pattern 7: Testing a COMPUTE handler

```python
"""Tests for the record-validator handler (pattern: testing a COMPUTE handler)."""

from __future__ import annotations

import pytest

from shop.nodes.record_validator.handlers.handler_record_validator import (
    HandlerRecordValidator,
)
from shop.nodes.record_validator.models.model_record_validator_input import (
    ModelRecordValidatorInput,
)

HANDLER = HandlerRecordValidator()


def test_valid_record_passes() -> None:
    response = HANDLER.handle(
        ModelRecordValidatorInput(username="ana_k", age=30, country="de")
    )
    assert response.is_valid
    assert response.errors == []


@pytest.mark.parametrize(
    ("username", "age", "country", "expected"),
    [
        ("Ana!", 30, "DE", "username: 3-32 lower-case letters, digits or _"),
        ("ana_k", 12, "DE", "age: must be between 18 and 130"),
        ("ana_k", 30, "XX", "country: XX is not supported"),
    ],
)
def test_each_rule_reports_its_error(
    username: str, age: int, country: str, expected: str
) -> None:
    response = HANDLER.handle(
        ModelRecordValidatorInput(username=username, age=age, country=country)
    )
    assert not response.is_valid
    assert response.errors == [expected]
```

---

## Related documentation

- [Handler Authoring Guide](handler-authoring-guide.md)
- [Common Pitfalls](onex-node-building-08-common-pitfalls.md)
- [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)
- [Model Intent Architecture](../architecture/onex-model-intent-architecture.md)
- [Contract System](../architecture/onex-contract-system.md)
