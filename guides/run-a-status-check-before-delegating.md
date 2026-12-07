---
type: guide
status: draft
date: "2026-12-07"
title: "Run a status check before delegating a task"
topics: [extension, orchestrator, delegation, gate, onex]
refs:
  - guides/build-an-extension-effect-node.md
  - guides/onex-plugin-quickstart.md
  - guides/handler-authoring-guide.md
summary: "For a developer who finished Connect your first service to OmniNode. Add a second node, gated_delegate, that asks your status service about a named service and starts a delegated task only when the answer is healthy. It runs as onex node gated_delegate and leaves ordinary onex delegate calls alone. Today delegation has no extension slot, so the node wraps it."
---

# Run a status check before delegating a task

You'll run `onex node gated_delegate`. Ordinary `onex delegate` calls won't change.

That is the whole shape of this guide. You add one new node to the `acme-status` extension from [Connect your first service to OmniNode](build-an-extension-effect-node.md). The node asks your status service about a named service, and starts a delegated task only when the service is healthy. Nothing is installed into delegation, and no delegation call is gated unless you start it through your node.

Delegation is the workflow you run with `onex delegate` after the [Delegation quickstart](onex-plugin-quickstart.md). Your new node starts a delegated task with a status check. If the service is healthy, delegation runs. If it is not, delegation never starts.

## What is and is not possible today

Read this first. It decides how the rest of the guide is built.

- **Delegation has no place to plug an extension in.** It has no list of steps you can add to, no hook before or after a task, no tool a task can call, and no provider or routing slot for your code. What shows this: its request refuses any field it does not know, its task types and acceptance criteria are fixed lists, and `onex delegate --help-all` lists no option that names a node. This was read at `omnimarket` 0.4.340.
- **What works today is wrapping.** You write your own orchestrator node. It runs your check, and then it calls the same delegation handler that `onex delegate` calls. The node you build here does exactly that.
- **The wrapper imports a class from `omnimarket`.** That class is not a documented, stable interface. The wrapper depends on the exact version of `omnimarket` it was tested with. Step 6 declares that dependency in the package, and every install command names the `omninode-onex` version that brings the same `omnimarket`. CI also runs the example against the newest versions, as an early warning when that class changes. That run can fail while the pinned run passes. The handler's own logic is tested without it, with a fake delegation.
- **The step list in the contract is a description today.** The local runner does not run it, and it does not check the names in it. A wrong node name there is not caught by `onex node`. A test in this guide checks the names instead.
- **The check is not part of the delegation's own record.** The check and the answer are in your node's result file, `.onex_state/workflow_result.json`. The run folder with `receipt.json` is written by `onex delegate`, not by this node.
- **One nearby path exists and is not a fit.** `onex delegate --test-file` and `--named-test` grade a *code* answer by tests you supply, after the model has answered. They run in a sandbox the runner builds. They cannot call your node, and they grade the answer, not your service.
- **Not tried:** the container stack with a broker. Everything here ran in one process on one machine, with a stand-in model.

Whether delegation will one day accept an extension is not stated in anything this guide could find. Do not plan around it.

## Start here

You need the finished `acme-status` project from the first guide. Open a terminal in the `acme` directory you made there and activate the environment. The environment holds `omninode-onex` 0.0.3, which brings the `omnimarket` this guide was tested with.

```bash
source .venv/bin/activate
cd acme-status
```

Every command from here on runs inside `acme-status` with the environment active.

## One request, there and back

You ask for a task on `billing`. The request goes through your check first, then through delegation, and the answer comes back up.

```text
onex node gated_delegate  {service: billing, prompt: ...}
  -> gated handler asks the status_check handler -> adapter asks the status service
  <- healthy: true
  -> gated handler hands the prompt to the delegation handler
     -> routing picks the first model -> the model answers -> the quality gate accepts
  <- the answer
  <- gated handler returns {healthy: true, delegated: true, answer: ...}
```

The inputs are wired by name. `service` goes to your check. `prompt` goes to delegation. The output carries the check's answer and delegation's answer together.

The ending depends on what the check says. The first two rows are the two rows of the table in the first guide, now with a second step behind them.

| What happens at the check | What the run does | You get |
|---|---|---|
| `billing` is up | Delegation runs. | Run completes, exit code 0. `healthy` true, `delegated` true, the answer. |
| `checkout` is down | Delegation never starts. A negative answer is still a successful check. | Run completes, exit code 0. `healthy` false, `delegated` false, no answer. |
| The status service cannot be reached | Your handler raises. Delegation never starts. | Run fails, exit code 1. No result. |
| Delegation cannot complete | The adapter raises. | Run fails, exit code 1. No result. |

There is a fifth ending that no table row shows: the status service answers, well-formed, but about a different service than you asked. A well-formed answer can still answer the wrong question. The status check handler from the first guide refuses it, whichever adapter supplied the report, so the gate sees a failed check and delegation never starts. Step 5 tests that with a faulty status service.

A down service does not fail the run, because "do not delegate now" is an answer. An unreachable status service does fail it, because nobody answered.

## Build it in order

### Step 1. What delegation gives back

Delegation's own answer type has dozens of fields. Your handler needs two, the text and the model. Define a small type for what the handler needs, so a change in delegation's shape stays inside one adapter.

File: [`src/acme_status/models/model_delegation_answer.py`](examples/acme-status/src/acme_status/models/model_delegation_answer.py)

```python
from pydantic import BaseModel, ConfigDict

__all__ = ["ModelDelegationAnswer"]


class ModelDelegationAnswer(BaseModel):
    """What delegation gives back: the answer text and the model that wrote it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: str
    model: str
```

The handler's written-down need, in the same way as the status source in step 3 of the first guide:

File: [`src/acme_status/protocols/protocol_delegation.py`](examples/acme-status/src/acme_status/protocols/protocol_delegation.py)

```python
from typing import Protocol, runtime_checkable

from acme_status.models.model_delegation_answer import ModelDelegationAnswer

__all__ = ["ProtocolDelegation"]


@runtime_checkable
class ProtocolDelegation(Protocol):
    """Hand one task to the existing delegation workflow and wait for its answer.

    An implementation returns the answer, or raises ModelOnexError when the
    delegation does not complete.
    """

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        """Run ``prompt`` through delegation."""
        ...
```

### Step 2. The adapter that calls delegation

This is the only file that knows about `omnimarket`. It builds the same request `onex delegate` builds, with the task type `document` and the source `external-client`, and refuses to return an answer unless delegation completed.

File: [`src/acme_status/adapters/adapter_delegation_onex.py`](examples/acme-status/src/acme_status/adapters/adapter_delegation_onex.py)

```python
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from omnimarket.models.delegation.wire.model_delegate_skill_request import (
    ModelDelegateSkillRequest,
)
from omnimarket.nodes.node_delegate_skill_orchestrator.handlers.handler_delegate_skill import (
    HandlerDelegateSkill,
)

from acme_status.models.model_delegation_answer import ModelDelegationAnswer

__all__ = ["AdapterDelegationOnex"]


class AdapterDelegationOnex:
    """Run a task through the same delegation handler that `onex delegate` runs."""

    def __init__(self, event_bus: object | None = None) -> None:
        self._handler = HandlerDelegateSkill(event_bus)  # type: ignore[arg-type]

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        request = ModelDelegateSkillRequest(
            prompt=prompt, task_type="document", source="external-client"
        )
        result = await self._handler.handle(request)
        if result is None or result.status != "completed":
            reason = "no answer" if result is None else result.error_message or result.status
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message=f"delegation did not complete: {reason}",
            )
        return ModelDelegationAnswer(answer=result.response, model=result.model_name)
```

### Step 3. The new node's input and output

Create the folders for the new node. The scaffold command writes files you do not need here, so make the folders by hand:

```bash
mkdir -p src/acme_status/nodes/gated_delegate/{models,handlers}
touch src/acme_status/nodes/gated_delegate/{__init__,models/__init__,handlers/__init__}.py
```

File: [`src/acme_status/nodes/gated_delegate/models/model_gated_delegate_input.py`](examples/acme-status/src/acme_status/nodes/gated_delegate/models/model_gated_delegate_input.py)

```python
from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelGatedDelegateInput"]


class ModelGatedDelegateInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1, description="Service that must be healthy first")
    prompt: str = Field(min_length=1, description="The task to delegate")
```

File: [`src/acme_status/nodes/gated_delegate/models/model_gated_delegate_output.py`](examples/acme-status/src/acme_status/nodes/gated_delegate/models/model_gated_delegate_output.py)

```python
from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelGatedDelegateOutput"]


class ModelGatedDelegateOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    healthy: bool = Field(description="The status check's answer")
    detail: str = ""
    delegated: bool = Field(description="True only when delegation ran")
    answer: str = ""
    model: str = ""
```

### Step 4. The handler

The handler is the whole workflow, in the order of the table above. It calls your existing `HandlerStatusCheck` directly, in the same process, and it calls delegation through the protocol. Both are replaceable in a test.

File: [`src/acme_status/nodes/gated_delegate/handlers/handler_gated_delegate.py`](examples/acme-status/src/acme_status/nodes/gated_delegate/handlers/handler_gated_delegate.py)

```python
from acme_status.adapters.adapter_delegation_onex import AdapterDelegationOnex
from acme_status.nodes.gated_delegate.models.model_gated_delegate_input import (
    ModelGatedDelegateInput,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_output import (
    ModelGatedDelegateOutput,
)
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.protocols.protocol_delegation import ProtocolDelegation

__all__ = ["HandlerGatedDelegate"]


class HandlerGatedDelegate:
    def __init__(
        self,
        event_bus: object | None = None,
        status: HandlerStatusCheck | None = None,
        delegation: ProtocolDelegation | None = None,
    ) -> None:
        self._status = status or HandlerStatusCheck()
        self._delegation = delegation or AdapterDelegationOnex(event_bus)

    async def handle(self, request: ModelGatedDelegateInput) -> ModelGatedDelegateOutput:
        # A failed check raises here and the run fails. Delegation never starts.
        check = self._status.handle(ModelStatusCheckInput(service=request.service))
        if not check.healthy:
            # A negative answer: the check worked, so the run completes without delegating.
            return ModelGatedDelegateOutput(
                service=check.service, healthy=False, detail=check.detail, delegated=False
            )
        result = await self._delegation.delegate(request.prompt)
        return ModelGatedDelegateOutput(
            service=check.service,
            healthy=True,
            delegated=True,
            answer=result.answer,
            model=result.model,
        )
```

The line `self._status.handle(...)` is where a failed check stops the run: it raises, and the line that calls delegation is never reached. The `if not check.healthy` branch is where a negative answer stops it, with a normal result.

### Step 5. Tests for both endings

The tests give the handler the in-memory status source from step 4 of the first guide and a fake delegation that records what it is asked. The last test gives the in-memory source a report about `billing` stored under the key `checkout`. Four tests cover the four rows of the table, and a fifth covers the wrong-question answer.

File: [`tests/test_gated_delegate_handler.py`](examples/acme-status/tests/test_gated_delegate_handler.py)

```python
import asyncio

import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_delegation_answer import ModelDelegationAnswer
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.gated_delegate.handlers.handler_gated_delegate import (
    HandlerGatedDelegate,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_input import (
    ModelGatedDelegateInput,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_output import (
    ModelGatedDelegateOutput,
)
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)

STATUS = HandlerStatusCheck(
    source=AdapterStatusSourceMemory(
        {
            "billing": ModelStatusReport(service="billing", state="up"),
            "checkout": ModelStatusReport(service="checkout", state="down", detail="database unreachable"),
        }
    )
)


class FakeDelegation:
    """Records the prompts it is given and answers with a fixed text."""

    def __init__(self, fails: bool = False) -> None:
        self.prompts: list[str] = []
        self._fails = fails

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        self.prompts.append(prompt)
        if self._fails:
            raise ModelOnexError(error_code=EnumCoreErrorCode.OPERATION_FAILED, message="no answer")
        return ModelDelegationAnswer(answer="Hello", model="fake-model")


def run_gated(delegation: FakeDelegation, service: str) -> ModelGatedDelegateOutput:
    handler = HandlerGatedDelegate(status=STATUS, delegation=delegation)
    request = ModelGatedDelegateInput(service=service, prompt="say hello in one word")
    return asyncio.run(handler.handle(request))


def test_a_healthy_service_lets_delegation_run() -> None:
    delegation = FakeDelegation()
    out = run_gated(delegation, "billing")
    assert delegation.prompts == ["say hello in one word"]
    assert (out.healthy, out.delegated, out.answer, out.model) == (True, True, "Hello", "fake-model")


def test_a_service_that_is_down_stops_before_delegation_with_a_negative_answer() -> None:
    delegation = FakeDelegation()
    out = run_gated(delegation, "checkout")
    assert delegation.prompts == []
    assert (out.healthy, out.delegated, out.detail) == (False, False, "database unreachable")


def test_a_failed_check_raises_and_delegation_never_starts() -> None:
    delegation = FakeDelegation()
    with pytest.raises(ModelOnexError) as raised:
        run_gated(delegation, "nope")
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND
    assert delegation.prompts == []


def test_a_delegation_that_does_not_complete_fails_the_run() -> None:
    with pytest.raises(ModelOnexError) as raised:
        run_gated(FakeDelegation(fails=True), "billing")
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED


def test_an_answer_about_another_service_stops_before_delegation() -> None:
    delegation = FakeDelegation()
    mislabeled = AdapterStatusSourceMemory({"checkout": ModelStatusReport(service="billing", state="up")})
    handler = HandlerGatedDelegate(status=HandlerStatusCheck(source=mislabeled), delegation=delegation)
    request = ModelGatedDelegateInput(service="checkout", prompt="say hello in one word")
    with pytest.raises(ModelOnexError) as raised:
        asyncio.run(handler.handle(request))
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED
    assert delegation.prompts == []
```

A second test reads the contract you are about to write and checks its step list, because the local runner does not.

File: [`tests/test_gated_delegate_contract.py`](examples/acme-status/tests/test_gated_delegate_contract.py)

```python
from pathlib import Path

import yaml

CONTRACT = Path(__file__).parent.parent / "src/acme_status/nodes/gated_delegate/contract.yaml"


def test_the_contract_lists_the_check_before_the_existing_delegation_workflow() -> None:
    contract = yaml.safe_load(CONTRACT.read_text())
    graph = contract["workflow_coordination"]["workflow_definition"]["execution_graph"]
    steps = [node["step_config"]["node"] for node in graph["nodes"]]
    assert steps == ["status_check", "node_delegate_skill_orchestrator"]
```

### Step 6. The contract, the entry point and the pin

The contract names the node, its models and its handler, the same way as step 10 of the first guide. The new part is `workflow_coordination`: it lists the two steps, your check first and the existing delegation workflow second.

File: [`src/acme_status/nodes/gated_delegate/contract.yaml`](examples/acme-status/src/acme_status/nodes/gated_delegate/contract.yaml)

```yaml
name: gated_delegate
node_type: ORCHESTRATOR_GENERIC
contract_version: {major: 1, minor: 0, patch: 0}
node_version: {major: 0, minor: 1, patch: 0}

input_model: acme_status.nodes.gated_delegate.models.model_gated_delegate_input.ModelGatedDelegateInput
output_model: acme_status.nodes.gated_delegate.models.model_gated_delegate_output.ModelGatedDelegateOutput

handler:
  module: acme_status.nodes.gated_delegate.handlers.handler_gated_delegate
  class: HandlerGatedDelegate
  input_model: acme_status.nodes.gated_delegate.models.model_gated_delegate_input.ModelGatedDelegateInput
handler_routing:
  default_handler: acme_status.nodes.gated_delegate.handlers.handler_gated_delegate:HandlerGatedDelegate

workflow_coordination:
  workflow_definition:
    workflow_metadata:
      workflow_name: gated_delegate
      workflow_version: {major: 1, minor: 0, patch: 0}
      description: Check a service's status, then delegate a task only if it is healthy.
    execution_graph:
      nodes:
        - node_id: check_status
          node_type: EFFECT_GENERIC
          description: Ask the status service how the named service is doing.
          step_config:
            node: status_check
        - node_id: delegate
          node_type: ORCHESTRATOR_GENERIC
          description: The existing delegation workflow, run only when the check says healthy.
          step_config:
            node: node_delegate_skill_orchestrator
    coordination_rules:
      execution_mode: sequential
      parallel_execution_allowed: false
      failure_recovery_strategy: fail_fast
      recovery_enabled: false

terminal_event: onex.evt.acme_status.gated_delegate-completed.v1
event_bus:
  subscribe_topics:
    - onex.cmd.acme_status.gated_delegate-requested.v1
  publish_topics:
    - onex.evt.acme_status.gated_delegate-completed.v1

descriptor:
  node_archetype: orchestrator
  purity: impure
  runtime_profiles: [effects]
  idempotent: false
  timeout_ms: 300000

required_env:
  - name: ACME_STATUS_URL
    description: Base URL of the status service; no default
```

Register the node, and declare what its wrapper imports. Step 2 imports a class from `omnimarket`, so the package must say so, at the version this guide was tested with. Replace `pyproject.toml`. It adds the `omnimarket` line and the `gated_delegate` entry point to the file from the first guide.

File: [`pyproject.toml`](examples/acme-status/pyproject.toml)

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "acme-status"
version = "0.1.0"
description = "Ask a status service how a named service is doing."
requires-python = ">=3.12"
dependencies = [
    "omnibase-core>=0.47.90,<0.48",
    "omnimarket==0.4.340",
]

[project.entry-points."onex.nodes"]
status_check = "acme_status.nodes.status_check"
gated_delegate = "acme_status.nodes.gated_delegate"

[tool.hatch.build.targets.wheel]
packages = ["src/acme_status"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```

Entry points are read when you install, so install again, then run every test you have:

```bash
uv pip install -e .
python -m pytest tests -q
```

```text
....................                                                     [100%]
22 passed in 10.32s
```

That is the 16 tests from the first guide and six new ones.

### Step 7. A stand-in model

Delegation needs a model to talk to. The Delegation quickstart uses your own model or a provider key. To try this section with neither, the example carries a stand-in, like the status service. It answers every request with the word `Hello`. It is not a model.

File: [`src/acme_status/local_model_service.py`](examples/acme-status/src/acme_status/local_model_service.py)

```python
"""A stand-in model server to try delegation against. It is not a real model.

Run it with:  python -m acme_status.local_model_service [port]
It answers every chat request with the word "Hello".
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

CHAT_REPLY = {
    "id": "stand-in",
    "object": "chat.completion",
    "created": 0,
    "model": "stand-in-model",
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "Hello"}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
}


class _ModelRequestHandler(BaseHTTPRequestHandler):
    def _reply(self, body: dict[str, object]) -> None:
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        self._reply({"object": "list", "data": [{"id": "stand-in-model", "object": "model"}]})

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._reply(CHAT_REPLY)

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(port: int = 8766) -> HTTPServer:
    """Bind on 127.0.0.1. Port 0 picks a free port; read it from ``server_port``."""
    return HTTPServer(("127.0.0.1", port), _ModelRequestHandler)


if __name__ == "__main__":
    make_server(int(sys.argv[1]) if len(sys.argv) > 1 else 8766).serve_forever()
```

Delegation reads the models it may use from a file in your home folder, `bifrost_overrides.yaml`. The example keeps the text of that file under another name, so `onex validate` does not mistake it for a node contract. It points both of delegation's local choices at the stand-in:

File: [`stand-in-model-overrides.txt`](examples/acme-status/stand-in-model-overrides.txt)

```yaml
backends:
  - backend_id: local-coder
    endpoint_url: "http://127.0.0.1:8766/v1/chat/completions"
    model_name: "stand-in-model"
  - backend_id: local-heavy-reasoning
    endpoint_url: "http://127.0.0.1:8766/v1/chat/completions"
    model_name: "stand-in-model"
```

### Step 8. Run it

If you did the Delegation quickstart, your home folder already holds your own model settings, and the next commands would overwrite them. To keep them, use a scratch home folder. It lasts as long as this terminal. The folder sits next to your project, not in it, so `onex validate` does not read it.

```bash
mkdir -p ../scratch-home && export HOME="$(cd ../scratch-home && pwd)"
python -m acme_status.local_status_service &
python -m acme_status.local_model_service &
sleep 1
mkdir -p "$HOME/.omninode/delegation"
cp stand-in-model-overrides.txt "$HOME/.omninode/delegation/bifrost_overrides.yaml"
```

First run the existing workflow alone, to know it works on its own:

<!-- walk: wait-port 8765 8766 -->
```bash
onex delegate "say hello in one word"
```

```text
Hello
```

It also prints a line starting `onex delegate: model stand-in-model` and a list of the files of the run, on standard error.

Now run it behind your check. This is the first row of the table, `billing` is up:

```bash
export ACME_STATUS_URL=http://127.0.0.1:8765
echo '{"service": "billing", "prompt": "say hello in one word"}' > input.json
onex node gated_delegate --input input.json
```

The run ends with `RuntimeLocal: result=completed` and exit code 0. It prints many log lines. One of them is a warning that a quality-gate event was not delivered. That event goes to a bus this local run does not have, and the run is not affected. The answer is in `.onex_state/workflow_result.json`, under `handler_result`:

```json
{
  "service": "billing",
  "healthy": true,
  "detail": "",
  "delegated": true,
  "answer": "Hello",
  "model": "stand-in-model"
}
```

The second row, `checkout` is down:

```bash
echo '{"service": "checkout", "prompt": "say hello in one word"}' > down.json
onex node gated_delegate --input down.json
```

The run completes with exit code 0, and delegation was never started:

```json
{
  "service": "checkout",
  "healthy": false,
  "detail": "database unreachable",
  "delegated": false,
  "answer": "",
  "model": ""
}
```

The third row. Stop the status service and ask about `billing` again:

<!-- walk: expect-exit 1 -->
```bash
kill %1
onex node gated_delegate --input input.json
```

The run ends with `RuntimeLocal: result=failed` and exit code 1, and prints only the same `SkillRoutingError` as in step 11 of the first guide. Stop the stand-in model:

```bash
kill %2
```

Keep this terminal open for step 9.

### Step 9. Run it from a wheel, from elsewhere

The same check as step 12 of the first guide, for the new node. Build the wheel again, because it now holds both nodes. Install it in a second fresh environment, next to the same `omninode-onex`, and run the node from a directory that is not the source directory. The two stand-ins from step 8 are stopped, so start them from the new environment. Your scratch home folder from step 8 already holds the model settings.

```bash
uv build --wheel
cd ..
uv venv --python 3.12 fresh-venv-gated
uv pip install --python fresh-venv-gated/bin/python acme-status/dist/acme_status-0.1.0-py3-none-any.whl omninode-onex==0.0.3
mkdir elsewhere-gated && cd elsewhere-gated
../fresh-venv-gated/bin/python -m acme_status.local_status_service &
../fresh-venv-gated/bin/python -m acme_status.local_model_service &
sleep 1
export ACME_STATUS_URL=http://127.0.0.1:8765
echo '{"service": "billing", "prompt": "say hello in one word"}' > input.json
../fresh-venv-gated/bin/onex node gated_delegate --input input.json
cp .onex_state/workflow_result.json up-result.json
echo '{"service": "checkout", "prompt": "say hello in one word"}' > down.json
../fresh-venv-gated/bin/onex node gated_delegate --input down.json
cp .onex_state/workflow_result.json down-result.json
```

Check the two answers. They are the first two runs of step 8, now from a wheel:

```bash
../fresh-venv-gated/bin/python - <<'PY'
import json

up = json.load(open("up-result.json"))["handler_result"]
assert (up["healthy"], up["delegated"], up["answer"], up["model"]) == (True, True, "Hello", "stand-in-model"), up
down = json.load(open("down-result.json"))["handler_result"]
assert (down["healthy"], down["delegated"], down["answer"]) == (False, False, ""), down
print("gated delegation from a wheel passed")
PY
```

```text
gated delegation from a wheel passed
```

Stop the two stand-ins:

```bash
kill %1 %2
```

To get back to your own home folder, close this terminal.

The example folder carries a longer version of this check as a script, [`check-delegate-composition.sh`](examples/acme-status/check-delegate-composition.sh). It also runs the failed-check ending and `onex delegate` alone. CI runs it, and CI also runs this page's own commands from an empty directory. You do not need the script to follow this guide.

---

## Where to go next

- [Connect your first service to OmniNode](build-an-extension-effect-node.md): the extension this guide builds on, and the sidebar on `onex plugins install`.
- [Delegation quickstart](onex-plugin-quickstart.md): try delegation with no code.
- [Handler Authoring Guide](handler-authoring-guide.md): the handler on its own.
