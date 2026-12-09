---
type: guide
status: current
date: "2026-09-02"
title: "ORCHESTRATOR Node Tutorial: Build a Data Processing Pipeline"
topics:
  - omnibase-core
  - node
  - building
  - orchestrator
  - tutorial
refs: []
summary: "A tutorial for building a Data Processing Pipeline Orchestrator that coordinates COMPUTE, EFFECT, and REDUCER nodes in workflows. Covers the rule that ORCHESTRATOR nodes emit events and intents but cannot return typed results, plus branching, execution modes, error handling, and testing. Aimed at advanced readers who have finished the other node tutorials."
---

# ORCHESTRATOR Node Tutorial: Build a Data Processing Pipeline

**Prerequisites**: the [COMPUTE](onex-node-building-03-compute-node-tutorial.md), [EFFECT](onex-node-building-04-effect-node-tutorial.md) and [REDUCER](onex-node-building-05-reducer-node-tutorial.md) node tutorials.
**What you'll build**: an ORCHESTRATOR node that plans a directory backup: it finds the files to back up and hands one request per file to the file-backup EFFECT node from the EFFECT tutorial.

Every file, command and output below was run against the current `omnibase_core` source: the tests pass, `onex validate` passes, and the outputs shown are what the commands printed.

## What an ORCHESTRATOR node is

An ORCHESTRATOR coordinates other nodes. It decides what work has to happen and in what order, and hands that work on; it does not do the work itself. Copying files belongs to an EFFECT node, arithmetic to a COMPUTE node, folding results into state to a REDUCER. An orchestrator that starts doing any of those has grown business logic it should not hold.

What an orchestrator produces is work for other nodes, expressed as events and requests; at the dispatch-engine level its output may carry `events[]` and `intents[]` but no `result` (see [Output rules for dispatch-engine handlers](#output-rules-for-dispatch-engine-handlers)). See [ONEX Four-Node Architecture](../architecture/onex-four-node-architecture.md) and [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md).

As a node, an orchestrator has the same handler shape as every other kind, `handle(self, request: ModelX) -> ModelY`. omnibase_core's own compliance orchestrator (`omnibase_core/nodes/node_compliance_orchestrator/`) is a small real example: its handler walks a directory for `contract.yaml` files and returns one check request per file for downstream COMPUTE nodes to process. This tutorial builds the same fan-out for backups.

## Project setup

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python omninode-onex
.venv/bin/onex init backups
cd backups
../.venv/bin/onex new node backup-workflow --type orchestrator
```

The scaffold writes `src/backups/nodes/backup_workflow/` with `contract.yaml`, `node_backup_workflow_orchestrator.py`, `handlers/handler_backup_workflow.py` and the two model files. The orchestrator contract is classified like this:

```yaml
node_type: ORCHESTRATOR_GENERIC

descriptor:
  node_archetype: orchestrator
  purity: impure
  runtime_profiles:
    - effects
  idempotent: false
  timeout_ms: 30000
```

The other entries (`input_model`, `output_model`, `handler`, `handler_routing`, `terminal_event`, `event_bus`) follow the same pattern as in the EFFECT tutorial.

## Define the models

**File**: `models/model_backup_workflow_input.py`

```python
"""Input model for backup-workflow."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelBackupWorkflowInput"]


class ModelBackupWorkflowInput(BaseModel):
    """The directory to back up."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_dir: str = Field(min_length=1, description="Directory to scan")
    pattern: str = Field(default="*", min_length=1, description="Glob for files")
```

**File**: `models/model_backup_step_request.py` (one unit of work for the EFFECT node)

```python
"""One backup request emitted by backup-workflow."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelBackupStepRequest"]


class ModelBackupStepRequest(BaseModel):
    """A request for the file-backup EFFECT node, one per file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_path: str = Field(min_length=1, description="File to back up")
```

**File**: `models/model_backup_workflow_output.py`

```python
"""Output model for backup-workflow."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from backups.nodes.backup_workflow.models.model_backup_step_request import (
    ModelBackupStepRequest,
)

__all__ = ["ModelBackupWorkflowOutput"]


class ModelBackupWorkflowOutput(BaseModel):
    """The work the orchestrator hands on: one backup request per file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    requests: list[ModelBackupStepRequest] = Field(default_factory=list)
    files_discovered: int = Field(ge=0, description="Files matched")
```

`ModelBackupStepRequest` has the same single field as the EFFECT tutorial's `ModelFileBackupInput`, so each entry can be sent to that node as its request.

## Implement the handler

**File**: `handlers/handler_backup_workflow.py`

```python
"""Handler for backup-workflow: fans out one backup request per file."""

from __future__ import annotations

from pathlib import Path

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from backups.nodes.backup_workflow.models.model_backup_step_request import (
    ModelBackupStepRequest,
)
from backups.nodes.backup_workflow.models.model_backup_workflow_input import (
    ModelBackupWorkflowInput,
)
from backups.nodes.backup_workflow.models.model_backup_workflow_output import (
    ModelBackupWorkflowOutput,
)

__all__ = ["HandlerBackupWorkflow"]


class HandlerBackupWorkflow:
    """Decides what work to do; does none of it.

    The handler lists the matching files and returns one request per file
    for the file-backup EFFECT node. Copying, hashing and writing stay in
    that node.
    """

    def handle(self, request: ModelBackupWorkflowInput) -> ModelBackupWorkflowOutput:
        root = Path(request.source_dir)
        if not root.is_dir():
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.DIRECTORY_NOT_FOUND,
                message="source directory does not exist",
                context={"source_dir": request.source_dir},
            )
        files = sorted(p for p in root.rglob(request.pattern) if p.is_file())
        return ModelBackupWorkflowOutput(
            requests=[ModelBackupStepRequest(source_path=str(p)) for p in files],
            files_discovered=len(files),
        )
```

Points to note:

- **Plans, does not perform.** The handler reads a directory listing to decide what to do, and returns the requests. It opens no file and writes nothing.
- **Deterministic order.** Files are sorted, so the same directory always yields the same list of requests.
- **Structured error.** A missing directory raises `ModelOnexError` with `DIRECTORY_NOT_FOUND`.
- **No envelope, no wrapper.** The handler returns its typed response. Turning the requests into messages on the bus is the runtime's job.

The scaffolded `node_backup_workflow_orchestrator.py` is a stub whose `orchestrate()` raises `NotImplementedError`. Leave it.

## Write tests

**File**: `tests/test_backup_workflow_handler.py`

```python
"""Tests for the backup-workflow handler."""

from __future__ import annotations

from pathlib import Path

import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from backups.nodes.backup_workflow.handlers.handler_backup_workflow import (
    HandlerBackupWorkflow,
)
from backups.nodes.backup_workflow.models.model_backup_workflow_input import (
    ModelBackupWorkflowInput,
)


def test_one_request_per_matching_file(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_text("b", encoding="utf-8")
    (tmp_path / "c.log").write_text("c", encoding="utf-8")

    response = HandlerBackupWorkflow().handle(
        ModelBackupWorkflowInput(source_dir=str(tmp_path), pattern="*.txt")
    )

    assert response.files_discovered == 2
    assert [Path(r.source_path).name for r in response.requests] == ["a.txt", "b.txt"]


def test_empty_directory_emits_no_work(tmp_path: Path) -> None:
    response = HandlerBackupWorkflow().handle(
        ModelBackupWorkflowInput(source_dir=str(tmp_path))
    )
    assert (response.files_discovered, response.requests) == (0, [])


def test_missing_directory_raises_structured_error(tmp_path: Path) -> None:
    with pytest.raises(ModelOnexError) as raised:
        HandlerBackupWorkflow().handle(
            ModelBackupWorkflowInput(source_dir=str(tmp_path / "absent"))
        )
    assert raised.value.error_code == EnumCoreErrorCode.DIRECTORY_NOT_FOUND
```

```bash
uv pip install --python ../.venv/bin/python pytest
../.venv/bin/python -m pytest tests -q
```

```text
...                                                                      [100%]
3 passed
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

Install the project (`uv pip install --python ../.venv/bin/python -e .`), make a directory with two text files, and run the contract through `RuntimeLocal` with the `run_local.py` helper from the [first-node tutorial](omnibase-core-first-node.md#step-8-validate-and-run-the-node):

```bash
mkdir -p docs && echo one > docs/a.txt && echo two > docs/b.txt
echo '{"source_dir": "docs", "pattern": "*.txt"}' > input.json
../.venv/bin/python run_local.py src/backups/nodes/backup_workflow/contract.yaml input.json
```

The run prints the two `DEGRADED BUS` lines (no event bus is attached to a local run) and `result: completed`. The response in `.onex_state/workflow_result.json`:

```text
  "handler_result": {
    "requests": [
      {
        "source_path": "docs/a.txt"
      },
      {
        "source_path": "docs/b.txt"
      }
    ],
    "files_discovered": 2
  }
```

## Declaring the workflow in the contract

The steps of a multi-node workflow, and which step depends on which, are declared in the orchestrator's contract under `workflow_coordination.workflow_definition`. For the backup: plan, back up each file, then fold the results in a reducer. Append this to `contract.yaml`:

```yaml
workflow_coordination:
  workflow_definition:
    workflow_metadata:
      workflow_name: directory_backup
      workflow_version: {major: 1, minor: 0, patch: 0}
      description: Back up every matching file of a directory, then fold the results.
    execution_graph:
      nodes:
        - node_id: plan_backups
          node_type: ORCHESTRATOR_GENERIC
          description: List the files and emit one backup request each
        - node_id: back_up_file
          node_type: EFFECT_GENERIC
          description: Copy one file into the backup store
          depends_on: [plan_backups]
        - node_id: summarize
          node_type: REDUCER_GENERIC
          description: Fold the backup results into a summary
          depends_on: [back_up_file]
```

The block is read as a `ModelContractWorkflowDefinition` (`omnibase_core.models.contracts`):

- `workflow_metadata` names the workflow; `workflow_name` is required.
- `execution_graph.nodes` lists the steps. Each has a `node_id` and a `node_type`, and optionally `depends_on` (a list of other `node_id`s). Both are plain strings; the examples use the node-kind names `COMPUTE_GENERIC`, `EFFECT_GENERIC`, `REDUCER_GENERIC` and `ORCHESTRATOR_GENERIC`, but the model does not check that a `node_type` is one of them. Other keys on a step, such as `description` and `step_config`, are ignored by this model.
- When the block is validated as a `ModelContractWorkflowDefinition`, a `depends_on` entry that names an undeclared `node_id` is rejected: `Execution graph node 'back_up_file' depends on undeclared node_id(s): ['nope']`. In the project above, `onex validate` and `RuntimeLocal` both accepted a contract with such an entry, so do not rely on them to catch it.
- The graph's key is `nodes`. Unknown keys are ignored rather than rejected, so a graph written under `steps:` validates and is empty.
- `coordination_rules` is an optional free-form mapping, not checked by this model.

Adding the block leaves `onex validate` passing and the local run above unchanged. omnimarket's `node_seam_read_orchestrator/contract.yaml` is a large published example of the same shape.

### The `NodeOrchestrator` base class

`omnibase_core.nodes` also exports `NodeOrchestrator`, a base class that executes a loaded workflow definition itself. Its entry point is `async def process(self, input_data: ModelOrchestratorInput) -> ModelOrchestratorOutput`. What to know before using it:

- Without a loaded workflow definition, `process` raises `ModelOnexError` with `ORCHESTRATOR_STRUCT_WORKFLOW_NOT_LOADED`.
- `ModelOrchestratorInput` requires a `workflow_id` and a list of `steps`, each a `ModelWorkflowStep` (`omnibase_core.models.contracts.model_workflow_step`). A step needs `step_name` and a `step_type` of `compute`, `effect`, `reducer`, `orchestrator`, `parallel` or `custom`; its `step_id` and `depends_on` entries are UUIDs.
- `EnumExecutionMode` has `SEQUENTIAL`, `PARALLEL` and `BATCH` for use. `CONDITIONAL` and `STREAMING` are reserved: the executor rejects them with `ModelOnexError`.
- The work it hands on is a list of `ModelAction` (`omnibase_core.models.orchestrator.model_action`). An action requires `action_type` (`EnumActionType`: `COMPUTE`, `EFFECT`, `REDUCE`, `ORCHESTRATE`, `CUSTOM`), `target_node_type`, `payload`, `lease_id` and `epoch`. The payload must implement `ProtocolActionPayload`: use a class from `omnibase_core.models.orchestrator.payloads` such as `ModelDataActionPayload`, `ModelFilesystemActionPayload` or `ModelTransformationActionPayload`, never a plain `dict`.
- `ModelOrchestratorOutput` reports the execution status, the completed, failed and skipped steps, and the actions emitted (`actions_emitted`).

For a new node, the handler shape above is the path `onex new node` scaffolds.

## Output rules for dispatch-engine handlers

A message handler registered directly with the dispatch engine returns a `ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`). For the ORCHESTRATOR kind its validators accept `events[]` and `intents[]` and reject `projections[]` and a `result` (`ORCHESTRATOR cannot set result - use events[] and intents[] only`). The [EFFECT tutorial](onex-node-building-04-effect-node-tutorial.md#output-rules-for-dispatch-engine-handlers) has the table for all four kinds. A node handler written as in this tutorial never builds one.

## Troubleshooting

- **The workflow graph is empty after loading**: the graph is under a key other than `nodes`.
- **`ModuleNotFoundError` when running the node**: install the project with `uv pip install --python ../.venv/bin/python -e .`.
- **`Sign in first: run onex login.`**: see the note under Project setup in the [EFFECT tutorial](onex-node-building-04-effect-node-tutorial.md#project-setup).
- **`patterns` check lists a method name**: the entry point is `handle`; `onex validate` reports `process`, `run` and `execute` as too generic (the check passes with the issue listed; `onex validate --strict` fails it).

## Next steps

- [Patterns Catalog](onex-node-building-07-patterns-catalog.md): the patterns from these tutorials side by side.
- [Common Pitfalls](onex-node-building-08-common-pitfalls.md): what goes wrong most often.
- [Node Types](onex-node-building-02-node-types.md): when to choose which kind.
