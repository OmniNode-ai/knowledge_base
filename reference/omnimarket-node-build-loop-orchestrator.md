---
type: reference
status: current
date: "2026-09-02"
title: "OmniMarket node_build_loop_orchestrator"
topics:
  - omnimarket
  - nodes
  - onex-runtime
refs: []
---

# Build Loop Orchestrator Node

This node orchestrates the build loop process, coordinating build phases and managing execution lifecycle.

## Overview
The Build Loop Orchestrator manages the execution flow of build processes, handling command intents, dispatching tasks, and aggregating results. The phases run in the order CLOSING_OUT, VERIFYING, FILLING, CLASSIFYING, BUILDING, COMPLETE.

## Integration
1. **Start**: publish a `ModelOrchestratorStartCommand` to `onex.cmd.omnimarket.build-loop-orchestrator-start.v1`, or call `HandlerBuildLoopOrchestrator(event_bus=...).handle(request=command)` (async) in process, or run `python -m omnimarket.nodes.node_build_loop_orchestrator --max-cycles 1 --dry-run`.
2. **Progress**: phase changes are published to `onex.evt.omnimarket.build-loop-orchestrator-phase-transition.v1`; the cycle ends on `onex.evt.omnimarket.build-loop-orchestrator-completed.v1`, or `onex.evt.omnimarket.build-loop-failed.v1` on an unhandled error.
3. **Result**: `handle()` returns a `ModelOrchestratorResult` (`cycles_completed`, `cycles_failed`, `cycle_summaries`, `total_tickets_dispatched`).

The live runner's own environment configuration (LLM endpoints, Linear team
id, worktree paths) is `ModelLiveRunnerConfig`; no current code path uses it,
and it is not a field on the start command.

## Key Components
- `ModelOrchestratorStartCommand`: Initiates the build loop process. Fields:
  `correlation_id` (required), `mode` (`build`/`close_out`/`full`/`observe`,
  default `full`), `max_cycles`, `skip_closeout`, `max_tickets`, `dry_run`,
  `requested_at` (required). `model_config` sets `extra="forbid"` — unknown
  fields raise a validation error.
- `ModelPhaseCommandIntent`: Declared build phase instruction model; the handler does not use it
- `ModelLiveRunnerConfig`: Live runner environment configuration (LLM
  endpoints, Linear team targeting, filesystem paths) — not part of the
  start command and used by no current code path
- `ModelOrchestratorCompletedEvent`: Declared completion event model; the handler does not use it
- `ModelDispatchMetrics`: Performance metrics and KPIs (produced only by the legacy dispatch adapter)
- `ModelDispatchTrace`: Detailed execution tracing (produced only by the legacy dispatch adapter)
- `ModelOrchestratorState`: Declared orchestrator status model; the handler does not use it
- `ModelOrchestratorResult`: What `handle()` returns
- `ModelLoopCycleSummary`: Summary of build loop iteration

## Usage Example
```python
from datetime import UTC, datetime
from uuid import uuid4

from omnimarket.nodes.node_build_loop_orchestrator.models import (
    ModelOrchestratorStartCommand,
)

# correlation_id and requested_at are required; extra="forbid" rejects any
# field not declared on the model.
command = ModelOrchestratorStartCommand(
    correlation_id=uuid4(),
    mode="build",
    max_cycles=1,
    max_tickets=5,
    dry_run=False,
    requested_at=datetime.now(UTC),
)
# Send command to HandlerBuildLoopOrchestrator(event_bus=...).handle(request=command)
# (async; the constructor requires a keyword-only `event_bus`)
```
