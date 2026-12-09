---
type: guide
status: current
date: "2026-09-02"
title: "EFFECT Node Tutorial: Build a File Backup System"
topics:
  - omnibase-core
  - node
  - building
  - effect
  - tutorial
refs: []
summary: "A tutorial for building a File Backup Node that performs atomic file operations with transaction support, retry logic, circuit breaker patterns, and rollback handling. Offers the recommended ModelServiceEffect wrapper or the NodeEffect base class, plus testing and troubleshooting. For intermediate developers following the node tutorials."
---

# EFFECT Node Tutorial: Build a File Backup System

**Prerequisites**: [What is a Node?](onex-node-building-01-what-is-a-node.md), [Node Types](onex-node-building-02-node-types.md), and the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md), which this tutorial follows step for step.
**What you'll build**: an EFFECT node that copies a file into a backup directory, atomically and without writing the same content twice.

Every file, command and output below was run against the current `omnibase_core` source: the tests pass, `onex validate` passes, and the outputs shown are what the commands printed.

## What an EFFECT node is

An EFFECT node is the one place in an ONEX system where I/O happens: files, databases, HTTP calls, message brokers. COMPUTE and REDUCER nodes are pure and must not touch the outside world; when they need something written or fetched, an EFFECT node does it. See [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md) for how the four node kinds hand work to each other.

Like every node, an EFFECT node is a directory holding a `contract.yaml`, a `handlers/` package and a `models/` package. The contract names the handler class and the two models; the runtime reads the contract, builds the typed request from the incoming message, calls the handler, and reports the response. The node class holds no logic.

The handler has the canonical shape used by every node kind:

```python
class HandlerSomething:
    def handle(self, request: ModelSomethingInput) -> ModelSomethingOutput:
        ...
```

What makes it an EFFECT handler is only that it does I/O, and that the contract says so (`descriptor.purity: impure`). Two rules follow from doing I/O:

- **Dependencies come in through the constructor.** A location, a client or a store is a constructor argument, so a test passes its own and the runtime passes the real one.
- **Failures are raised as `ModelOnexError`** with an `EnumCoreErrorCode` and a `context` dict, with the original exception chained by `from`.

The handler never takes, reads or returns an event envelope. The [Handler Authoring Guide](handler-authoring-guide.md) covers the shape in full; this tutorial applies it to a file backup.

## Project setup

`omninode-onex` installs the `onex` command and pins `omnibase-core`. If a command answers `Sign in first: run onex login.`, run `onex login` and repeat it: in the current source, the `onex` launcher that `omninode-onex` installs checks for a stored sign-in before every command except a short list (`login`, `logout`, `update`, `uninstall`, `doctor`, `settings` and a few others). Create a project and scaffold an effect node:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python omninode-onex
.venv/bin/onex init file-backup
cd file-backup
../.venv/bin/onex new node file-backup --type effect
```

The scaffold writes the node package `src/file_backup/nodes/file_backup/`:

```text
contract.yaml
node_file_backup_effect.py
handlers/handler_file_backup.py
models/model_file_backup_input.py
models/model_file_backup_output.py
```

The generated contract (its comments removed), which you do not edit for this tutorial:

```yaml
name: file_backup

node_type: EFFECT_GENERIC

contract_version: {major: 1, minor: 0, patch: 0}
node_version: {major: 0, minor: 1, patch: 0}

input_model: file_backup.nodes.file_backup.models.model_file_backup_input.ModelFileBackupInput
output_model: file_backup.nodes.file_backup.models.model_file_backup_output.ModelFileBackupOutput

handler:
  module: file_backup.nodes.file_backup.handlers.handler_file_backup
  class: HandlerFileBackup
  input_model: file_backup.nodes.file_backup.models.model_file_backup_input.ModelFileBackupInput

handler_routing:
  default_handler: file_backup.nodes.file_backup.handlers.handler_file_backup:HandlerFileBackup

terminal_event: onex.evt.file_backup.file_backup-completed.v1

descriptor:
  node_archetype: effect
  purity: impure
  runtime_profiles:
    - effects
  idempotent: false
  timeout_ms: 30000

event_bus:
  subscribe_topics:
    - onex.cmd.file_backup.file_backup-requested.v1
  publish_topics:
    - onex.evt.file_backup.file_backup-completed.v1

golden_path: []
dod_evidence: []
```

What the contract says:

- `node_type: EFFECT_GENERIC` and `descriptor.node_archetype: effect` classify the node; `purity: impure` and `idempotent: false` declare that it does I/O and that a repeat is not assumed safe.
- `input_model` and `output_model` are dotted paths to the two model classes.
- `handler` (module, class, input model) and `handler_routing.default_handler` (`module:ClassName`) both bind `HandlerFileBackup`. The local runtime reads both; keep them pointing at the same class.
- `event_bus` declares the command topic the node consumes and the event topic it publishes, in the `onex.cmd.<package>.<name>.v1` / `onex.evt.<package>.<name>.v1` form. `terminal_event` is the topic the runtime treats as the completion signal.

## Define the request and response models

**File**: `src/file_backup/nodes/file_backup/models/model_file_backup_input.py`

```python
"""Input model for file-backup."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelFileBackupInput"]


class ModelFileBackupInput(BaseModel):
    """The typed request the handler receives."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_path: str = Field(min_length=1, description="File to back up")
```

**File**: `src/file_backup/nodes/file_backup/models/model_file_backup_output.py`

```python
"""Output model for file-backup."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelFileBackupOutput"]


class ModelFileBackupOutput(BaseModel):
    """The typed response the handler returns."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_path: str = Field(description="The file that was backed up")
    backup_path: str = Field(description="Where the copy was written")
    sha256: str = Field(description="SHA-256 of the copied bytes")
    bytes_copied: int = Field(description="Size of the copy in bytes")
    already_present: bool = Field(description="True if an identical backup existed")
```

Both models are frozen and `extra="forbid"`: an unknown field is a validation error, not silently dropped data. `onex validate` allows one model class per file.

## Implement the handler

**File**: `src/file_backup/nodes/file_backup/handlers/handler_file_backup.py`

```python
"""Handler for file-backup: copies one file into a content-addressed backup."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from file_backup.nodes.file_backup.models.model_file_backup_input import (
    ModelFileBackupInput,
)
from file_backup.nodes.file_backup.models.model_file_backup_output import (
    ModelFileBackupOutput,
)

__all__ = ["HandlerFileBackup"]


class HandlerFileBackup:
    """Canonical definition-B handler: typed request in, typed response out.

    The backup location arrives through the constructor. The copy is named
    after its content hash and written to a temporary file that is renamed
    into place, so a reader never sees a half-written backup and a retry of
    the same request writes nothing new.
    """

    def __init__(self, state_root: Path = Path(".onex_state")) -> None:
        self._backup_dir = state_root / "backups"

    def handle(self, request: ModelFileBackupInput) -> ModelFileBackupOutput:
        source = Path(request.source_path)
        try:
            data = source.read_bytes()
        except FileNotFoundError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.FILE_NOT_FOUND,
                message="source file does not exist",
                context={"source_path": request.source_path},
            ) from exc
        except OSError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.FILE_READ_ERROR,
                message="could not read the source file",
                context={"source_path": request.source_path},
            ) from exc

        digest = hashlib.sha256(data).hexdigest()
        target = self._backup_dir / f"{source.stem}.{digest[:12]}{source.suffix}"
        already_present = target.exists()
        if not already_present:
            partial = target.with_name(target.name + ".partial")
            try:
                self._backup_dir.mkdir(parents=True, exist_ok=True)
                partial.write_bytes(data)
                os.replace(partial, target)
            except OSError as exc:
                partial.unlink(missing_ok=True)
                raise ModelOnexError(
                    error_code=EnumCoreErrorCode.FILE_WRITE_ERROR,
                    message="could not write the backup",
                    context={"backup_path": str(target)},
                ) from exc

        return ModelFileBackupOutput(
            source_path=request.source_path,
            backup_path=str(target),
            sha256=digest,
            bytes_copied=len(data),
            already_present=already_present,
        )
```

Points to note:

- **The constructor takes `state_root`.** The local runtime passes its own disk-state root when a handler's constructor declares a parameter with that name; a test passes a temporary directory.
- **Atomic write.** The bytes go to a `.partial` file first and `os.replace` renames it into place, so a reader sees either no backup or a complete one. If the write fails, the partial file is removed.
- **Safe to repeat.** The backup is named after a prefix of its SHA-256, so backing up unchanged content a second time finds the existing copy and writes nothing. A caller or runtime that retries a request does not multiply files.
- **Structured errors.** A missing source raises `FILE_NOT_FOUND`, an unreadable one `FILE_READ_ERROR`, a failed write `FILE_WRITE_ERROR`, each with the path passed as `context`. The message of such an error reads, for example, `[ONEX_CORE_021_FILE_NOT_FOUND] source file does not exist`.
- **I/O and nothing else.** The handler holds no bus client, publisher or cache, and returns a plain response model.

The scaffolded `node_file_backup_effect.py` is a stub class whose `apply_effect()` raises `NotImplementedError`. Leave it as it is: the runtime resolves the handler from the contract.

## Write tests

The handler is an ordinary class, so the tests build a request, call `handle()`, and point the handler at pytest's `tmp_path`. No container or runtime is involved.

**File**: `tests/test_file_backup_handler.py`

```python
"""Tests for the file-backup handler."""

from __future__ import annotations

from pathlib import Path

import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from file_backup.nodes.file_backup.handlers.handler_file_backup import (
    HandlerFileBackup,
)
from file_backup.nodes.file_backup.models.model_file_backup_input import (
    ModelFileBackupInput,
)


def test_copies_the_file(tmp_path: Path) -> None:
    source = tmp_path / "notes.txt"
    source.write_text("hello\n", encoding="utf-8")

    response = HandlerFileBackup(state_root=tmp_path / "state").handle(
        ModelFileBackupInput(source_path=str(source))
    )

    assert Path(response.backup_path).read_text(encoding="utf-8") == "hello\n"
    assert response.bytes_copied == 6
    assert response.already_present is False


def test_same_content_is_written_once(tmp_path: Path) -> None:
    source = tmp_path / "notes.txt"
    source.write_text("hello\n", encoding="utf-8")
    handler = HandlerFileBackup(state_root=tmp_path / "state")
    request = ModelFileBackupInput(source_path=str(source))

    first = handler.handle(request)
    second = handler.handle(request)

    assert first.backup_path == second.backup_path
    assert second.already_present is True
    assert len(list((tmp_path / "state" / "backups").iterdir())) == 1


def test_missing_source_raises_structured_error(tmp_path: Path) -> None:
    with pytest.raises(ModelOnexError) as raised:
        HandlerFileBackup(state_root=tmp_path).handle(
            ModelFileBackupInput(source_path=str(tmp_path / "absent.txt"))
        )
    assert raised.value.error_code == EnumCoreErrorCode.FILE_NOT_FOUND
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

To run the node, install the project so its package is importable (`uv pip install --python ../.venv/bin/python -e .`) and hand the contract and a JSON request to `RuntimeLocal`, using the `run_local.py` helper from the [first-node tutorial](omnibase-core-first-node.md#step-8-validate-and-run-the-node):

```bash
echo "some notes" > notes.txt
echo '{"source_path": "notes.txt"}' > input.json
../.venv/bin/python run_local.py src/file_backup/nodes/file_backup/contract.yaml input.json
```

```text
RuntimeLocal DEGRADED BUS: kind=unknown reason=no bus binding was declared for this runtime; it uses the in-memory bus and its events go nowhere recorded=1 not_delivered=1
RuntimeLocal DEGRADED BUS (unknown): no bus binding was declared for this runtime; it uses the in-memory bus and its events go nowhere; 1 event(s) recorded, 1 not delivered
result: completed
```

The `DEGRADED BUS` lines say that the local run has no event bus attached, so the completion event is recorded but not delivered anywhere. The handler's response is in `.onex_state/workflow_result.json`, and the backup was written under the runtime's state root:

```text
  "handler_result": {
    "source_path": "notes.txt",
    "backup_path": ".onex_state/backups/notes.af94040caa54.txt",
    "sha256": "af94040caa54ae89a0460096007629185ce8d17256b0ba0ed7691ef4500449bf",
    "bytes_copied": 11,
    "already_present": false
  }
```

Run it again and `already_present` is `true`.

## Retries, timeouts and failures

The handler above does not retry. Keep it that way: a handler that is safe to call twice, as this one is, lets the caller or the runtime decide whether to retry, and a handler that retries internally hides failures and multiplies wall time. If an operation needs its own deadline, such as an HTTP call, set the timeout on the client the handler uses. The scaffold sets `descriptor.timeout_ms: 30000` in the contract as the node's declared time budget.

`omnibase_core.nodes` also exports `NodeEffect`, a separate base class for effect nodes configured by an `effect_subcontract` in YAML: a list of I/O operations plus subcontract-level defaults for retry, circuit breaker and transaction. Its entry point is `async def process(self, input_data: ModelEffectInput) -> ModelEffectOutput`. Know its limits before choosing it:

- With neither a `handler_routing.default_handler` nor an `effect_subcontract` loaded, `process` raises `ModelOnexError` with `CONFIGURATION_ERROR` and the message `Effect subcontract not loaded`.
- Only the subcontract-level `default_retry_policy` and the input's `circuit_breaker_enabled` flag are applied. Per-operation `retry_policy`, `circuit_breaker` and `response_handling` settings are parsed but not honoured.
- Timeouts are checked at the start of each retry attempt, not during an operation, so an operation that starts in time can run past the window. See [EFFECT Timeout Behavior](../architecture/onex-effect-timeout-behavior.md).

For a new node, the handler shape in this tutorial is the path `onex new node` scaffolds.

## Output rules for dispatch-engine handlers

Below the node handlers sits a lower-level interface: a message handler registered directly with the dispatch engine (`ProtocolMessageHandler` in `omnibase_core.protocols.runtime`) takes an event envelope and returns a `ModelHandlerOutput` (`omnibase_core.models.dispatch.model_handler_output`). Its validators enforce what each node kind may produce:

| Node kind | May produce | Rejected |
|-----------|-------------|----------|
| EFFECT | `events[]` | `intents[]`, `projections[]`, `result` |
| COMPUTE | `result` | `events[]`, `intents[]`, `projections[]` |
| REDUCER | `projections[]` | `events[]`, `intents[]`, `result` |
| ORCHESTRATOR | `events[]`, `intents[]` | `projections[]`, `result` |

A node handler written as in this tutorial never builds a `ModelHandlerOutput` or touches an envelope.

## Troubleshooting

- **`ModuleNotFoundError` when running the node**: install the project with `uv pip install --python ../.venv/bin/python -e .`; `RuntimeLocal` imports the handler by the dotted path in the contract.
- **`patterns` check lists a method name**: `onex validate` reports generic names such as `process` and `execute` as an issue (the check still passes, and `onex validate --strict` makes it fail). The handler's entry point is `handle`.
- **`Sign in first: run onex login.`**: see the note under Project setup.
- **Tests cannot import the package**: run pytest from the project root, so `pythonpath = ["src"]` from `pyproject.toml` applies.

## Next steps

- [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md): fold events into state without I/O, and describe side effects as intents for an EFFECT node to carry out.
- [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md): coordinate several nodes.
- [Handler Authoring Guide](handler-authoring-guide.md): error-code selection, what is safe to put in an error message, and multi-operation routing.
- [Node Class Hierarchy](../architecture/onex-node-class-hierarchy.md): the base classes in `omnibase_core.nodes`.
