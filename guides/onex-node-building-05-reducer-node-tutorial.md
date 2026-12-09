---
type: guide
status: current
date: "2026-09-02"
title: "REDUCER Node Tutorial: Build a Pure FSM Metrics Aggregator"
topics:
  - omnibase-core
  - node
  - building
  - reducer
  - tutorial
refs: []
summary: "A tutorial on building a Pure FSM Metrics Aggregator REDUCER node, presented in two approaches: the recommended ModelServiceReducer wrapper and the NodeReducer base class. Explains the FSM-driven architecture, pure state transitions, intent execution, and testing. For intermediate readers who have completed the prerequisites."
---

# REDUCER Node Tutorial: Build a Pure FSM Metrics Aggregator

**Prerequisites**: [What is a Node?](onex-node-building-01-what-is-a-node.md), [Node Types](onex-node-building-02-node-types.md), the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md) and the [EFFECT Node Tutorial](onex-node-building-04-effect-node-tutorial.md).
**What you'll build**: a REDUCER node that folds metric samples into a running aggregate and asks for a warning to be logged when a value crosses a threshold.

Every file, command and output below was run against the current `omnibase_core` source: the tests pass, `onex validate` passes, and the outputs shown are what the commands printed.

## What a REDUCER node is

A REDUCER folds events into state. Written as a function it is

```text
delta(state, event) -> (new_state, intents[])
```

and it is **pure**: no I/O, no clock, no hidden instance state. The same state and event always give the same new state. When the fold decides that something should happen in the outside world (a log line, a write, a notification), the reducer does not do it. It returns an **intent**, a typed description of the side effect, and an EFFECT node carries it out. That split is what makes a reducer safe to replay.

As a node, a reducer has the same handler shape as every other kind: `handle(self, request: ModelX) -> ModelY`. The two arguments and two results of `delta` are composed into one request and one response. omnibase_core's own compliance report reducer (`omnibase_core/nodes/node_compliance_report_reducer/`) does exactly this: its request model holds `state` and `check_result`, and its response model holds the new `state` and the `intents`.

The caller owns the state. The handler receives it in each request and returns the next one; it keeps nothing between calls.

## Project setup

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python omninode-onex
.venv/bin/onex init metrics
cd metrics
../.venv/bin/onex new node metrics-aggregator --type reducer
```

The scaffold writes `src/metrics/nodes/metrics_aggregator/` with `contract.yaml`, `node_metrics_aggregator_reducer.py`, `handlers/handler_metrics_aggregator.py` and the input and output model files. The reducer contract differs from the effect one in its classification:

```yaml
node_type: REDUCER_GENERIC

descriptor:
  node_archetype: reducer
  purity: pure
  runtime_profiles:
    - reducers
  idempotent: true
  timeout_ms: 30000
```

`purity: pure` and `idempotent: true` are the promise this tutorial's handler keeps. The `handler`, `handler_routing`, `input_model`, `output_model`, `terminal_event` and `event_bus` entries follow the same pattern as in the EFFECT tutorial.

## Define the models

`onex validate` allows one model class per file, so the sample, the state, the request and the response each get a file in `models/`.

**File**: `models/model_metric_sample.py` (the event)

```python
"""One metric sample for metrics-aggregator."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelMetricSample"]


class ModelMetricSample(BaseModel):
    """One observed value: the event the reducer folds in."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str = Field(min_length=1, description="Where the value was measured")
    value: float = Field(description="The measured value")
```

**File**: `models/model_metrics_state.py` (the state)

```python
"""Aggregate state for metrics-aggregator."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelMetricsState"]


class ModelMetricsState(BaseModel):
    """Running aggregate. The empty state is the default."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    count: int = Field(default=0, ge=0, description="Samples folded in so far")
    total: float = Field(default=0.0, description="Sum of all values")
    minimum: float | None = Field(default=None, description="Smallest value")
    maximum: float | None = Field(default=None, description="Largest value")
```

**File**: `models/model_metrics_aggregator_input.py` (the request: state plus event)

```python
"""Input model for metrics-aggregator."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from metrics.nodes.metrics_aggregator.models.model_metric_sample import (
    ModelMetricSample,
)
from metrics.nodes.metrics_aggregator.models.model_metrics_state import (
    ModelMetricsState,
)

__all__ = ["ModelMetricsAggregatorInput"]


class ModelMetricsAggregatorInput(BaseModel):
    """The current state and the sample to fold into it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: ModelMetricsState = Field(default_factory=ModelMetricsState)
    sample: ModelMetricSample
    alert_above: float | None = Field(
        default=None, description="Emit a warning intent for values above this"
    )
```

**File**: `models/model_metrics_aggregator_output.py` (the response: new state plus intents)

```python
"""Output model for metrics-aggregator."""

from __future__ import annotations

from omnibase_core.models.reducer.model_intent import ModelIntent
from pydantic import BaseModel, ConfigDict, Field

from metrics.nodes.metrics_aggregator.models.model_metrics_state import (
    ModelMetricsState,
)

__all__ = ["ModelMetricsAggregatorOutput"]


class ModelMetricsAggregatorOutput(BaseModel):
    """The new state and the side effects the reducer asks for."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: ModelMetricsState
    intents: list[ModelIntent] = Field(default_factory=list)
```

Every model is frozen, so the handler cannot change the state it was given; it builds a new one. The empty state is the default, so the first request needs only a sample.

## Implement the handler

**File**: `handlers/handler_metrics_aggregator.py`

```python
"""Handler for metrics-aggregator: folds one sample into the running aggregate."""

from __future__ import annotations

from omnibase_core.models.reducer.model_intent import ModelIntent
from omnibase_core.models.reducer.payloads import ModelPayloadLogEvent

from metrics.nodes.metrics_aggregator.models.model_metrics_aggregator_input import (
    ModelMetricsAggregatorInput,
)
from metrics.nodes.metrics_aggregator.models.model_metrics_aggregator_output import (
    ModelMetricsAggregatorOutput,
)
from metrics.nodes.metrics_aggregator.models.model_metrics_state import (
    ModelMetricsState,
)

__all__ = ["HandlerMetricsAggregator"]


class HandlerMetricsAggregator:
    """Pure reducer: (state, sample) -> (new_state, intents).

    No I/O, no clock, no instance state. The caller owns the state and passes
    it in with each sample; an EFFECT node carries out any intent returned.
    """

    def handle(
        self, request: ModelMetricsAggregatorInput
    ) -> ModelMetricsAggregatorOutput:
        state, value = request.state, request.sample.value
        new_state = ModelMetricsState(
            count=state.count + 1,
            total=state.total + value,
            minimum=value if state.minimum is None else min(state.minimum, value),
            maximum=value if state.maximum is None else max(state.maximum, value),
        )

        intents: list[ModelIntent] = []
        if request.alert_above is not None and value > request.alert_above:
            intents.append(
                ModelIntent(
                    intent_type="log_event",
                    target="metrics_alerts",
                    payload=ModelPayloadLogEvent(
                        level="WARNING",
                        message="metric value above threshold",
                        context={
                            "source": request.sample.source,
                            "value": value,
                            "threshold": request.alert_above,
                        },
                    ),
                    priority=8,
                )
            )
        return ModelMetricsAggregatorOutput(state=new_state, intents=intents)
```

Points to note:

- **Pure fold.** The new state depends only on the old state and the sample. Nothing is read from or written to the outside.
- **Intents with typed payloads.** `ModelIntent` (`omnibase_core.models.reducer.model_intent`) has `intent_type`, `target`, `payload` and `priority` fields. `payload` must be an object that implements `ProtocolIntentPayload`, so use a payload class from `omnibase_core.models.reducer.payloads`: `ModelPayloadLogEvent` and `ModelPayloadMetric` for logging and metrics, `ModelPayloadPersistState` for persistence, `ModelPayloadWrite` and `ModelPayloadHTTP` for I/O, `ModelPayloadNotify` for notifications, and `ModelPayloadExtension` for anything else. A plain `dict` is not accepted. Keep `intent_type` equal to the payload's own `intent_type` (`"log_event"` here); a mismatch logs a routing warning.
- **Priority runs from 1 to 10, and higher is more urgent.**
- **Each intent gets a fresh `intent_id`** (a UUID) when it is built. Compare intents by type and payload, not as whole objects.
- `ModelIntent` is the general-purpose extension intent. omnibase_core keeps a separate set of typed intents for its own infrastructure (registration, persistence, lifecycle) in `omnibase_core.models.intents`.

The scaffolded `node_metrics_aggregator_reducer.py` is a stub whose `reduce_state()` raises `NotImplementedError`. Leave it; the runtime resolves the handler from the contract.

## Write tests

Reducer tests are plain synchronous functions: build a request, call `handle()`, carry the returned state into the next request.

**File**: `tests/test_metrics_aggregator_handler.py`

```python
"""Tests for the metrics-aggregator handler."""

from __future__ import annotations

from omnibase_core.models.reducer.payloads import ModelPayloadLogEvent

from metrics.nodes.metrics_aggregator.handlers.handler_metrics_aggregator import (
    HandlerMetricsAggregator,
)
from metrics.nodes.metrics_aggregator.models.model_metric_sample import (
    ModelMetricSample,
)
from metrics.nodes.metrics_aggregator.models.model_metrics_aggregator_input import (
    ModelMetricsAggregatorInput,
)
from metrics.nodes.metrics_aggregator.models.model_metrics_state import (
    ModelMetricsState,
)

HANDLER = HandlerMetricsAggregator()


def _fold(values: list[float], alert_above: float | None = None):
    state, intents = ModelMetricsState(), []
    for value in values:
        response = HANDLER.handle(
            ModelMetricsAggregatorInput(
                state=state,
                sample=ModelMetricSample(source="api", value=value),
                alert_above=alert_above,
            )
        )
        state = response.state
        intents.extend(response.intents)
    return state, intents


def test_folds_samples_into_the_aggregate() -> None:
    state, intents = _fold([120.0, 80.0, 100.0])
    assert (state.count, state.total) == (3, 300.0)
    assert (state.minimum, state.maximum) == (80.0, 120.0)
    assert intents == []


def test_value_above_threshold_emits_a_log_intent() -> None:
    _, intents = _fold([120.0, 900.0], alert_above=500.0)
    assert len(intents) == 1
    payload = intents[0].payload
    assert isinstance(payload, ModelPayloadLogEvent)
    assert payload.level == "WARNING"
    assert payload.context["value"] == 900.0


def test_same_input_gives_the_same_state() -> None:
    assert _fold([1.0, 2.0])[0] == _fold([1.0, 2.0])[0]


def test_input_state_is_not_changed() -> None:
    before = ModelMetricsState(count=1, total=5.0, minimum=5.0, maximum=5.0)
    HANDLER.handle(
        ModelMetricsAggregatorInput(
            state=before, sample=ModelMetricSample(source="api", value=7.0)
        )
    )
    assert before.count == 1
```

```bash
uv pip install --python ../.venv/bin/python pytest
../.venv/bin/python -m pytest tests -q
```

```text
....                                                                     [100%]
4 passed
```

## Validate and run the node

```bash
../.venv/bin/onex --verbose validate .
```

```text
Validating ....
  [PASS] architecture
  [PASS] union-usage
  [PASS] contracts
  [PASS] patterns
All validations passed!
```

Each check also prints a `Files processed` count, left out here because it depends on what else is in your project directory.

Install the project (`uv pip install --python ../.venv/bin/python -e .`) and run it through `RuntimeLocal` with the `run_local.py` helper from the [first-node tutorial](omnibase-core-first-node.md#step-8-validate-and-run-the-node). Save this as `input.json`:

```json
{
  "state": {"count": 2, "total": 200.0, "minimum": 80.0, "maximum": 120.0},
  "sample": {"source": "api", "value": 900.0},
  "alert_above": 500.0
}
```

```bash
../.venv/bin/python run_local.py src/metrics/nodes/metrics_aggregator/contract.yaml input.json
```

The run prints the same two `DEGRADED BUS` lines as in the EFFECT tutorial (no event bus is attached to a local run) and `result: completed`. The response in `.onex_state/workflow_result.json`:

```text
  "handler_result": {
    "state": {
      "count": 3,
      "total": 1100.0,
      "minimum": 80.0,
      "maximum": 900.0
    },
    "intents": [
      {
        "intent_id": "ac39e7aa-62f6-4ae2-99cc-71cd0a01023c",
        "intent_type": "log_event",
        "target": "metrics_alerts",
        "payload": {
          "intent_type": "log_event",
          "level": "WARNING",
          "message": "metric value above threshold",
          "context": {
            "source": "api",
            "value": 900.0,
            "threshold": 500.0
          }
        },
        "priority": 8,
        "lease_id": null,
        "epoch": null
      }
    ]
  }
```

The reducer has only described the warning. Logging it is an EFFECT node's job.

## Declaring the state machine

A reducer's states and the triggers that move it between them can be declared in the contract under `state_machine`, as an FSM (finite state machine) subcontract. For this aggregator the lifecycle is small: it starts `empty` and moves to `collecting` on the first sample. Append this to `contract.yaml`:

```yaml
state_machine:
  version: {major: 1, minor: 0, patch: 0}
  state_machine_name: metrics_aggregator_fsm
  state_machine_version: {major: 1, minor: 0, patch: 0}
  description: "Lifecycle of one metrics aggregate."
  initial_state: empty
  terminal_states: []
  error_states: []
  states:
    - version: {major: 1, minor: 0, patch: 0}
      state_name: empty
      state_type: operational
      description: "No sample folded yet."
    - version: {major: 1, minor: 0, patch: 0}
      state_name: collecting
      state_type: operational
      description: "At least one sample folded."
  transitions:
    - version: {major: 1, minor: 0, patch: 0}
      transition_name: empty_to_collecting_on_sample
      from_state: empty
      to_state: collecting
      trigger: sample_received
    - version: {major: 1, minor: 0, patch: 0}
      transition_name: collecting_to_collecting_on_sample
      from_state: collecting
      to_state: collecting
      trigger: sample_received
```

The block is validated against `ModelFSMSubcontract` (`omnibase_core.models.contracts.subcontracts.model_fsm_subcontract`), which is strict:

- `version`, `state_machine_name`, `state_machine_version`, `description` and `initial_state` are required; a block without `version` is rejected.
- Versions are structured mappings (`{major: 1, minor: 0, patch: 0}`), not strings.
- Each state carries its own `version`, `state_name`, `state_type` and `description`. Terminal and error states are listed at the machine level in `terminal_states` and `error_states`.
- Each transition carries `version`, `transition_name`, `from_state`, `to_state` and `trigger`. A transition guard is a condition with `condition_name`, `condition_type` and a three-token `expression` of the form `field operator value`.

Adding the block leaves `onex validate` passing and the local run above unchanged. omnimarket's `node_ab_compare_reducer/contract.yaml` declares its FSM the same way.

### The `NodeReducer` base class

`omnibase_core.nodes` also exports `NodeReducer`, a base class that executes such a state machine itself. Its entry point is

```python
async def process(
    self,
    input_data: ModelReducerInput[T_Input],
    projection_intents: tuple[ModelProjectionIntent, ...] = (),
) -> ModelReducerOutput[T_Output]
```

and it does less than its input fields suggest:

- It raises `ModelOnexError` with `VALIDATION_ERROR` (`FSM contract not loaded`) when the node has no state machine loaded.
- Each call runs **one** FSM transition, for the trigger named in `input_data.metadata.trigger` (default `"process"`).
- The output's `result` is the input `data`, passed through unchanged. Nothing is summed, windowed or de-duplicated; `conflicts_resolved` is always 0 and `batches_processed` 1. `process` does not read `conflict_resolution`; `reduction_type` is handed to the FSM context and, like `streaming_mode`, copied into the output.
- The output's `intents` include the FSM's intents and one projection intent per entry in `projection_intents`, and `fsm_metadata` records the old and new state, the transition name and whether it succeeded.
- It holds FSM state on the instance (`get_current_state`, `get_state_history`, `is_complete`, `snapshot_state`, `restore_state`), so an instance must not be shared between threads.

Aggregation arithmetic is therefore always your code. Put it in a handler, as above.

## Troubleshooting

- **`ValidationError` on `payload`**: the payload is a `dict`. Use a class from `omnibase_core.models.reducer.payloads`.
- **The state does not accumulate between runs**: by design. The reducer keeps nothing; pass the previous response's `state` in the next request.
- **`ModuleNotFoundError` when running the node**: install the project with `uv pip install --python ../.venv/bin/python -e .`.
- **`Sign in first: run onex login.`**: see the note under Project setup in the [EFFECT tutorial](onex-node-building-04-effect-node-tutorial.md#project-setup).

## Next steps

- [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md): coordinate an EFFECT, a COMPUTE and a REDUCER node.
- [Model Intent Architecture](../architecture/onex-model-intent-architecture.md): how intents travel from reducers to effects.
- [Patterns Catalog](onex-node-building-07-patterns-catalog.md): the reducer pattern next to the other three.
