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

This catalog collects the patterns that come up again and again when building ONEX nodes, grouped by node kind. Each one is a contract, a handler and its models, in the shape `onex new node` scaffolds. The handlers and tests shown here were run against the current `omnibase_core` source: the tests pass and `onex validate` passes on the project that holds them (the models the page only describes were written from those descriptions).

The node tutorials build complete examples step by step: [COMPUTE](onex-node-building-03-compute-node-tutorial.md), [EFFECT](onex-node-building-04-effect-node-tutorial.md), [REDUCER](onex-node-building-05-reducer-node-tutorial.md) and [ORCHESTRATOR](onex-node-building-06-orchestrator-node-tutorial.md). This page assumes you have read at least the COMPUTE one.

## What every pattern shares

- **A contract** (`contract.yaml`) classifies the node (`node_type: COMPUTE_GENERIC`, `EFFECT_GENERIC`, `REDUCER_GENERIC` or `ORCHESTRATOR_GENERIC`, plus `descriptor.node_archetype` and `descriptor.purity`), names the input and output models by dotted path, binds the handler through `handler` and `handler_routing.default_handler`, and declares the node's topics under `event_bus`.
- **A handler class** with one method, `handle(self, request: ModelX) -> ModelY`. It takes no event envelope and returns no output wrapper; the runtime does that. Its dependencies are constructor arguments.
- **Models** that are frozen and `extra="forbid"`, one class per file.
- **A node class** that holds no logic. The scaffold writes a stub; leave it.

`onex new node <name> --type <kind>` lays these out under `src/<package>/nodes/<name>/` with `handlers/` and `models/` packages. The examples here put the protocols a handler depends on in `src/<package>/protocols/`; `onex validate` does not require that. The omnimarket repository keeps its nodes under `src/omnimarket/nodes/node_<name>/`, and its [node tree](https://github.com/OmniNode-ai/omnimarket/tree/v0.4.320/src/omnimarket/nodes) shows the layout at scale.

What each kind may do:

| Kind | Purity | Does |
|------|--------|------|
| COMPUTE | pure | Transforms its request into a response. No I/O. |
| EFFECT | impure | Performs I/O and reports what happened. |
| REDUCER | pure | Folds an event into state; describes side effects as intents. No I/O. |
| ORCHESTRATOR | impure | Decides what work other nodes do, and in what order. |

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

## EFFECT patterns

### Pattern 3: Storage behind an injected protocol

The handler depends on a protocol, not on a database client. Production passes a real client; tests pass a fake. The protocol lives in the project's `protocols/` package:

**File**: `src/shop/protocols/protocol_user_repository.py`

```python
"""The storage seam the user-store handler depends on."""

from __future__ import annotations

from uuid import UUID

from typing import Protocol

__all__ = ["ProtocolUserRepository"]


class ProtocolUserRepository(Protocol):
    """Whatever stores users: a database client in production, a fake in tests."""

    def upsert_user(self, user_id: UUID, email: str) -> bool:
        """Store the user; return True if a new row was created."""
        ...
```

**File**: `handlers/handler_user_store.py`

```python
"""Handler for user-store: writes one user through an injected repository."""

from __future__ import annotations

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from shop.nodes.user_store.models.model_user_store_input import ModelUserStoreInput
from shop.nodes.user_store.models.model_user_store_output import (
    ModelUserStoreOutput,
)
from shop.protocols.protocol_user_repository import ProtocolUserRepository

__all__ = ["HandlerUserStore"]


class HandlerUserStore:
    """The repository is a constructor argument typed by a protocol."""

    def __init__(self, repository: ProtocolUserRepository) -> None:
        self._repository = repository

    def handle(self, request: ModelUserStoreInput) -> ModelUserStoreOutput:
        try:
            created = self._repository.upsert_user(request.user_id, request.email)
        except ConnectionError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.DATABASE_OPERATION_ERROR,
                message="could not store the user",
                context={"user_id": str(request.user_id)},
            ) from exc
        return ModelUserStoreOutput(user_id=request.user_id, created=created)
```

The request carries `user_id: UUID` and `email: str`; the response `user_id` and `created: bool`. `onex validate`'s `patterns` check reports a field named `*_id` that is typed `str` and asks for `UUID`. The driver's own exception is caught at the boundary and re-raised as `ModelOnexError` with the original chained, so callers see one error type.

### Pattern 4: External API call

A call to a third-party service, kept safe to repeat. Three rules: the call has a bounded timeout, it carries an idempotency key derived from the request so that a repeat cannot charge twice, and the handler does not retry by itself.

**File**: `src/shop/protocols/protocol_payment_gateway.py`

```python
"""The payment-provider seam the payment-charge handler depends on."""

from __future__ import annotations

from typing import Protocol

__all__ = ["ProtocolPaymentGateway"]


class ProtocolPaymentGateway(Protocol):
    """A payment provider client. It must honour the idempotency key."""

    def charge(
        self, amount_cents: int, currency: str, idempotency_key: str, timeout_s: float
    ) -> str:
        """Charge once per idempotency key and return the provider's reference."""
        ...
```

**File**: `handlers/handler_payment_charge.py`

```python
"""Handler for payment-charge: one idempotent call to a payment provider."""

from __future__ import annotations

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from shop.nodes.payment_charge.models.model_payment_charge_input import (
    ModelPaymentChargeInput,
)
from shop.nodes.payment_charge.models.model_payment_charge_output import (
    ModelPaymentChargeOutput,
)
from shop.protocols.protocol_payment_gateway import ProtocolPaymentGateway

__all__ = ["HandlerPaymentCharge"]


class HandlerPaymentCharge:
    """Bounded, idempotent, and silent about retries: the caller decides."""

    def __init__(
        self, gateway: ProtocolPaymentGateway, timeout_s: float = 10.0
    ) -> None:
        self._gateway = gateway
        self._timeout_s = timeout_s

    def handle(self, request: ModelPaymentChargeInput) -> ModelPaymentChargeOutput:
        try:
            reference = self._gateway.charge(
                amount_cents=request.amount_cents,
                currency=request.currency,
                idempotency_key=f"order-{request.order_id}",
                timeout_s=self._timeout_s,
            )
        except TimeoutError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.TIMEOUT,
                message="payment provider did not answer in time",
                context={"order_id": str(request.order_id)},
            ) from exc
        return ModelPaymentChargeOutput(
            order_id=request.order_id, provider_reference=reference
        )
```

Because the call is idempotent, whoever sits above the handler can retry it safely. A handler that loops on failure itself hides the failure and multiplies wall time. The `NodeEffect` base class has its own contract-driven retry and circuit-breaker settings, with limits described in the [EFFECT Node Tutorial](onex-node-building-04-effect-node-tutorial.md#retries-timeouts-and-failures).

---

## REDUCER patterns

### Pattern 5: Order state machine

A reducer that applies one trigger to an order. The allowed transitions are a table; anything not in it is refused. The request holds the current state and the trigger; the response holds the new state and an intent describing what should be logged.

**File**: `models/model_order_state.py`

```python
"""Order state for order-state."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

__all__ = ["ModelOrderState"]

OrderStatus = Literal["pending", "paid", "shipped", "cancelled"]


class ModelOrderState(BaseModel):
    """Where one order stands."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    order_id: UUID
    status: OrderStatus = "pending"
```

**File**: `handlers/handler_order_state.py`

```python
"""Handler for order-state: applies one trigger to an order."""

from __future__ import annotations

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from omnibase_core.models.reducer.model_intent import ModelIntent
from omnibase_core.models.reducer.payloads import ModelPayloadLogEvent

from shop.nodes.order_state.models.model_order_state import ModelOrderState
from shop.nodes.order_state.models.model_order_state_input import (
    ModelOrderStateInput,
)
from shop.nodes.order_state.models.model_order_state_output import (
    ModelOrderStateOutput,
)

__all__ = ["HandlerOrderState"]

# (from_status, trigger) -> to_status. Anything not listed is refused.
_TRANSITIONS: dict[tuple[str, str], str] = {
    ("pending", "payment_received"): "paid",
    ("pending", "cancel"): "cancelled",
    ("paid", "shipped"): "shipped",
    ("paid", "cancel"): "cancelled",
}


class HandlerOrderState:
    """Pure reducer: (state, trigger) -> (new_state, intents)."""

    def handle(self, request: ModelOrderStateInput) -> ModelOrderStateOutput:
        current = request.state
        target = _TRANSITIONS.get((current.status, request.trigger))
        if target is None:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.VALIDATION_ERROR,
                message="transition not allowed",
                context={"status": current.status, "trigger": request.trigger},
            )
        new_state = ModelOrderState(order_id=current.order_id, status=target)
        intent = ModelIntent(
            intent_type="log_event",
            target="order_audit",
            payload=ModelPayloadLogEvent(
                level="INFO",
                message=f"order {current.order_id}: {current.status} -> {target}",
                context={"order_id": str(current.order_id)},
            ),
        )
        return ModelOrderStateOutput(state=new_state, intents=[intent])
```

The request model is `state: ModelOrderState` plus `trigger: Literal["payment_received", "shipped", "cancel"]`; the response is `state` plus `intents: list[ModelIntent]`. An intent's `payload` must be a typed payload from `omnibase_core.models.reducer.payloads`, never a `dict`. To declare the same states and transitions in the contract as a `state_machine` block, see [Declaring the state machine](onex-node-building-05-reducer-node-tutorial.md#declaring-the-state-machine); keep the contract's table and the handler's table in step, since the handler is what runs.

### Pattern 6: Metrics aggregation

A running aggregate (count, total, minimum, maximum) folded one sample at a time, with an intent when a value crosses a threshold. The [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md) builds it in full. The point of the pattern: the caller owns the state and passes it in with each event; the reducer keeps nothing between calls.

---

## ORCHESTRATOR patterns

### Pattern 7: Order processing workflow

The order of steps across nodes is declared in the orchestrator's contract as an execution graph. Each step names a node kind and the steps it depends on:

```yaml
workflow_coordination:
  workflow_definition:
    workflow_metadata:
      workflow_name: order_processing
      workflow_version: {major: 1, minor: 0, patch: 0}
      description: Validate, charge, record and confirm one order.
    execution_graph:
      nodes:
        - {node_id: validate_order, node_type: COMPUTE_GENERIC}
        - node_id: charge_payment
          node_type: EFFECT_GENERIC
          depends_on: [validate_order]
        - node_id: apply_payment
          node_type: REDUCER_GENERIC
          depends_on: [charge_payment]
        - node_id: send_confirmation
          node_type: EFFECT_GENERIC
          depends_on: [apply_payment]
```

A `depends_on` entry that names an undeclared step is rejected when the block is validated as a `ModelContractWorkflowDefinition`, but `onex validate` does not do that for you. The keys are explained in [Declaring the workflow in the contract](onex-node-building-06-orchestrator-node-tutorial.md#declaring-the-workflow-in-the-contract).

### Pattern 8: Fan-out

One request in, many units of work out: the orchestrator's handler discovers what has to be done and returns one request per item for another node. The [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md) builds it for file backups, and omnibase_core's `node_compliance_orchestrator` does the same for contract checks. The handler decides; it performs none of the work it hands out.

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

where `<kind>` is `cmd`, `evt`, `dlq`, `snapshot` or `intent`, for example `onex.cmd.shop.order_state-requested.v1` and `onex.evt.shop.order_state-completed.v1` as the scaffold writes them. There is no environment prefix. `build_topic` in `omnibase_core.topics` raises `ModelOnexError` for a name that does not match this form.

---

## Testing patterns

Handlers are ordinary classes: build a request, call `handle()`, assert on the response. No container, runtime or envelope is involved.

### Pattern 9: Testing a COMPUTE handler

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

### Pattern 10: Testing a REDUCER handler

```python
"""Tests for the order-state handler (pattern: testing a REDUCER handler)."""

from __future__ import annotations

from uuid import UUID

import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from shop.nodes.order_state.handlers.handler_order_state import HandlerOrderState
from shop.nodes.order_state.models.model_order_state import ModelOrderState
from shop.nodes.order_state.models.model_order_state_input import (
    ModelOrderStateInput,
)

HANDLER = HandlerOrderState()
ORDER = UUID("00000000-0000-0000-0000-000000000001")


def _apply(status: str, trigger: str):
    return HANDLER.handle(
        ModelOrderStateInput(
            state=ModelOrderState(order_id=ORDER, status=status), trigger=trigger
        )
    )


def test_payment_moves_pending_to_paid() -> None:
    response = _apply("pending", "payment_received")
    assert response.state.status == "paid"
    assert response.intents[0].payload.message == f"order {ORDER}: pending -> paid"


def test_shipping_an_unpaid_order_is_refused() -> None:
    with pytest.raises(ModelOnexError) as raised:
        _apply("pending", "shipped")
    assert raised.value.error_code == EnumCoreErrorCode.VALIDATION_ERROR


def test_same_input_same_state() -> None:
    assert _apply("paid", "shipped").state == _apply("paid", "shipped").state
```

An EFFECT handler is tested the same way, with a fake passed to its constructor. A fake only needs the methods the protocol declares (excerpt; imports omitted):

```python
class FakeGateway:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.keys: list[str] = []
        self._fail_with = fail_with

    def charge(
        self, amount_cents: int, currency: str, idempotency_key: str, timeout_s: float
    ) -> str:
        if self._fail_with is not None:
            raise self._fail_with
        self.keys.append(idempotency_key)
        return f"ch_{len(self.keys)}"


def test_charge_uses_the_order_as_idempotency_key() -> None:
    gateway, order_id = FakeGateway(), uuid4()
    request = ModelPaymentChargeInput(
        order_id=order_id, amount_cents=500, currency="EUR"
    )
    HandlerPaymentCharge(gateway).handle(request)
    HandlerPaymentCharge(gateway).handle(request)
    assert gateway.keys == [f"order-{order_id}"] * 2
```

---

## Related documentation

- [Handler Authoring Guide](handler-authoring-guide.md)
- [Common Pitfalls](onex-node-building-08-common-pitfalls.md)
- [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md)
- [Model Intent Architecture](../architecture/onex-model-intent-architecture.md)
- [Contract System](../architecture/onex-contract-system.md)
