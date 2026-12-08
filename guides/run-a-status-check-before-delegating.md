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

Suppose you only want to send a prompt to a model while `billing` is healthy. In [the first guide](build-an-extension-effect-node.md) you built the check. Here you put it in front of delegation. Delegation is what `onex delegate` does: it sends your prompt to a model chosen from your settings and gives you the model's answer. With the check in front, one command checks `billing`, then either sends the prompt or tells you why it stopped. You'll try all three endings: the prompt is sent, it is not sent because the service is down, and it is not sent because the check itself failed. A stand-in model answers, so you need no real model and no API key.

**Use `onex node gated_delegate` when you want the check.** This is a second node in your package, not a setting on `onex delegate`. If you run `onex delegate` directly, the check never runs.

**Want to see it run before building it?** With Python 3.12, [uv](https://docs.astral.sh/uv/) and ports 8765 and 8766 free, run `./guides/examples/acme-status/check-delegate-composition.sh` from a clone of [this repository](https://github.com/OmniNode-ai/knowledge_base). The first guide shows the clone command. The [script](examples/acme-status/check-delegate-composition.sh) installs the finished wheel and uses a local stand-in for the model. It takes a minute or two and prints little while it works. If a port is in use, it stops and says so. Its success line is `gated delegation passed: healthy delegates, down stops, unreachable fails`.

## What works today

- Delegation has no place to plug your code in: no list of steps you can add to, no hook before or after a task, and no option that names a node. You cannot add the check to `onex delegate` itself. That is true of `omnimarket` 0.4.340, the package that holds delegation and the version this guide was tested with.
- What works is wrapping: your own node runs the check, then calls delegation's code. [What enforces the check?](#what-enforces-the-check) explains the version pin this needs.
- A healthy answer describes the service at the moment of the check. It does not promise the service stays up while the model works.
- Nothing published says delegation will accept extensions later. Do not plan on it.

## Start here

You need the finished `acme-status` project from the first guide. Open a new Bash or Zsh terminal, so that no server or variable from the first guide is left in it. Go to the `acme` directory you made there and activate the environment. The environment holds `omninode-onex` 0.0.3, which brings the `omnimarket` this guide was tested with.

```bash
source .venv/bin/activate
cd acme-status
```

Stay in `acme-status` until the wheel test in step 9.

## One request, there and back

You ask for a task on `billing`. The request goes through your check first, then through delegation, and the answer comes back up.

```text
onex node gated_delegate  {service: billing, prompt: ...}
  -> gated handler asks the status_check handler -> adapter asks the status service
  <- healthy: true
  -> gated handler hands the prompt to the delegation handler
     -> delegation picks a model -> the model answers -> delegation checks the answer is usable
  <- the answer
  <- gated handler returns {healthy: true, delegated: true, answer: ...}
```

Only the service name goes to the status service. Only the prompt goes to delegation; the model doesn't receive the health report. The handler makes the decision before calling the model.

Read the exit code first. When it is 0, open `.onex_state/workflow_result.json` and read `delegated` under `handler_result`. It tells you whether the prompt went to the model. Step 8 shows a command that prints it.

| What happens at the check | What the run does | You get |
|---|---|---|
| `billing` is up and delegation completes | The prompt is sent. | Exit 0. `healthy: true`, `delegated: true`, answer and model name. |
| `checkout` is down (or a service reports `degraded`) | The prompt is **not** sent. | Exit 0. `healthy: false`, `delegated: false`, status detail. |
| No usable report: unreachable, unknown service, or a reply about the wrong service | The check raises before delegation. | Exit 1. The run prints an error, and the result file holds no answer. |
| The check passes, but delegation cannot complete | Delegation was attempted. | Exit 1. The run prints an error, and the result file holds no answer. |

"checkout is down" is a successful check. The status service answered, the run exits 0, and no prompt is sent. "I couldn't check checkout" is a failed check. There was no usable answer, the run exits 1, and no prompt is sent either. The first means "do not delegate now". The second means "something is broken, find out what".

### What enforces the check?

The Python handler in step 4 decides whether to call delegation. The YAML contract describes the two steps; the local runner does not execute that step list. A test checks its names, and a separate test checks that no prompt was sent on a negative answer.

The delegation code your node calls is the code `onex delegate` uses. It is an **undocumented Python interface** in `omnimarket`, so step 6 pins `omnimarket==0.4.340`. Before you upgrade `omninode-onex`, run this guide's tests and step 8 again. Our CI also runs the example against the newest versions as an early warning, and that run can fail while the pinned one passes.

Everything here runs in one process on one machine, with stand-ins for the status service and the model. It has not been tried on a deployment with a message broker. `onex delegate` writes a run folder with a `receipt.json`. This node does not, so read its answer from `.onex_state/workflow_result.json`.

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

This is the only adapter that imports `omnimarket`. It requests a `document` task with the source `external-client` and returns text and a model name only if delegation reports that it completed.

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
        request = ModelDelegateSkillRequest(prompt=prompt, task_type="document", source="external-client")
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
            return ModelGatedDelegateOutput(service=check.service, healthy=False, detail=check.detail, delegated=False)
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

### Step 5. Prove that a skipped task was never sent

The fake delegation records every prompt it receives. The assertion to watch is `delegation.prompts == []`: returning `delegated=False` wouldn't be enough if the handler had already sent the prompt. The last test asks about `checkout` but gives it a valid "up" report for `billing`; that prompt must not be sent either.

File: [`tests/test_gated_delegate_handler.py`](examples/acme-status/tests/test_gated_delegate_handler.py)

```python
import asyncio

import pytest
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
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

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

The last line should read `24 passed`: the 18 from the first guide, the five handler tests above and the contract test. The same deprecation warning as in the first guide appears above it. These tests use a fake delegation. Step 8 checks that the installed delegation handler can also call the stand-in model.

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
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hello"}, "finish_reason": "stop"}],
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    try:
        server = make_server(port)
    except OSError as exc:
        raise SystemExit(f"model service: cannot listen on port {port}: {exc.strerror}") from exc
    print(f"model service listening on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("model service stopped")
```

Delegation reads the models it may use from a file in your home folder, `.omninode/delegation/bifrost_overrides.yaml`. The example keeps the text of that file under another name, so `onex validate` does not mistake it for a node contract. Delegation has two local model slots, `local-coder` and `local-heavy-reasoning`. The file points both at the stand-in, so the stand-in answers whichever one delegation picks:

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

Use a new temporary directory for the demo's settings. The `env HOME=... ACME_STATUS_URL=...` prefix on the commands below applies only to that one `onex` command, so your shell, `uv` and your normal model settings stay as they were.

```bash
demo_dir="$(mktemp -d)"
mkdir -p "$demo_dir/.omninode/delegation"
cp stand-in-model-overrides.txt "$demo_dir/.omninode/delegation/bifrost_overrides.yaml"
python -m acme_status.local_status_service &
status_pid=$!
python -m acme_status.local_model_service &
model_pid=$!
sleep 1
```

Each stand-in prints a `listening` line. If either prints `cannot listen on port` instead, something else holds that port, and the run would talk to it in place of the stand-in. Stop the stand-in that did start with `kill "$status_pid" "$model_pid"`, free the port and run the block again. Your shell also prints a line such as `[1] 12345` for each background job, and may print `Terminated` when you stop one later. Both are normal.

First run the existing workflow alone, to know it works on its own:

<!-- walk: wait-port 8765 8766 -->
```bash
env HOME="$demo_dir" onex delegate "say hello in one word"
```

```text
Hello
```

The answer takes several seconds, and a terminal shows `waiting for a model` until it arrives. On standard error the command also prints one line such as `onex delegate: model stand-in-model, 6.2 s, cost $0.00, saved $0.00002`. Your time will differ.

Now run it behind your check, starting with the healthy case. `billing` is up:

```bash
echo '{"service": "billing", "prompt": "say hello in one word"}' > gated-up.json
env HOME="$demo_dir" ACME_STATUS_URL=http://127.0.0.1:8765 onex node gated_delegate --input gated-up.json
```

The log ends with `RuntimeLocal: result=completed`, and the exit code is 0. The run prints about 160 log lines. Among them are several `event not delivered` warnings, lines that say `using DEV-ONLY file overlay` about your `bifrost_overrides.yaml`, and the `DEGRADED BUS` lines you saw in the first guide. All of them are expected here. Most of the not-delivered warnings name `KAFKA_BOOTSTRAP_SERVERS`: delegation tries to publish progress events to a message broker, and this local run has only the in-memory bus. One of them, about a `quality-gate-result` event, includes `1 validation error for ModelEmitRequest`. That error is about delegation's own event, not your input. None of these lines changes the answer or the exit code. The answer is not printed. It is in `.onex_state/workflow_result.json`, under `handler_result`. Print it:

```bash
python -c 'import json; print(json.dumps(json.load(open(".onex_state/workflow_result.json"))["handler_result"], indent=2))'
```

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

Now the successful check with a negative answer. `checkout` is down:

```bash
echo '{"service": "checkout", "prompt": "say hello in one word"}' > gated-down.json
env HOME="$demo_dir" ACME_STATUS_URL=http://127.0.0.1:8765 onex node gated_delegate --input gated-down.json
python -c 'import json; print(json.dumps(json.load(open(".onex_state/workflow_result.json"))["handler_result"], indent=2))'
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

Now a failed check. Stop the status service and ask about `billing` again:

<!-- walk: expect-exit 1 -->
```bash
kill "$status_pid"
wait "$status_pid" 2>/dev/null || true
env HOME="$demo_dir" ACME_STATUS_URL=http://127.0.0.1:8765 onex node gated_delegate --input gated-up.json
```

The log ends with `RuntimeLocal: result=failed`, and the exit code is 1. Standard output holds the same kind of `SkillRoutingError` as in step 11 of the first guide, this time naming `gated_delegate`. Stop the stand-in model:

```bash
kill "$model_pid"
wait "$model_pid" 2>/dev/null || true
```

Keep this terminal open for step 9. That step uses `$demo_dir`, the active environment and the `acme-status` directory. If you closed the terminal, open a new one in `acme`, run `source .venv/bin/activate` and `cd acme-status`, then run the first three lines of this step again to recreate `$demo_dir`.

### Step 9. Run it from a wheel, from elsewhere

The same check as step 12 of the first guide, for the new node. Build the wheel again, because it now holds both nodes. Install it in a second fresh environment, next to the same `omninode-onex`, and run the node from a directory that is not the source directory. The two stand-ins from step 8 are stopped, so start them from the new environment. The demo settings are still in `$demo_dir`.

```bash
uv build --wheel
cd ..
uv venv --python 3.12 fresh-venv-gated
uv pip install --python fresh-venv-gated/bin/python acme-status/dist/acme_status-0.1.0-py3-none-any.whl omninode-onex==0.0.3
mkdir -p elsewhere-gated && cd elsewhere-gated
../fresh-venv-gated/bin/python -m acme_status.local_status_service &
status_pid=$!
../fresh-venv-gated/bin/python -m acme_status.local_model_service &
model_pid=$!
sleep 1
```

Look for the two `listening` lines again. Then run the healthy case and the down case, and keep a copy of each result:

<!-- walk: wait-port 8765 8766 -->
```bash
echo '{"service": "billing", "prompt": "say hello in one word"}' > gated-up.json
env HOME="$demo_dir" ACME_STATUS_URL=http://127.0.0.1:8765 ../fresh-venv-gated/bin/onex node gated_delegate --input gated-up.json
cp .onex_state/workflow_result.json up-result.json
echo '{"service": "checkout", "prompt": "say hello in one word"}' > gated-down.json
env HOME="$demo_dir" ACME_STATUS_URL=http://127.0.0.1:8765 ../fresh-venv-gated/bin/onex node gated_delegate --input gated-down.json
cp .onex_state/workflow_result.json down-result.json
```

Check the two answers. They are the first two runs of step 8, now from a wheel:

```bash
../fresh-venv-gated/bin/python - <<'PY'
import json

up_run = json.load(open("up-result.json"))
down_run = json.load(open("down-result.json"))
assert (up_run["result"], down_run["result"]) == ("completed", "completed"), (up_run["result"], down_run["result"])
up = up_run["handler_result"]
assert (up["healthy"], up["delegated"], up["answer"], up["model"]) == (True, True, "Hello", "stand-in-model"), up
down = down_run["handler_result"]
assert (down["healthy"], down["delegated"], down["answer"]) == (False, False, ""), down
print("gated delegation from a wheel passed")
PY
```

```text
gated delegation from a wheel passed
```

Stop the two stand-ins, go back to the project and delete the demo settings:

```bash
kill "$status_pid" "$model_pid"
wait "$status_pid" "$model_pid" 2>/dev/null || true
cd ../acme-status
rm -rf "$demo_dir"
```

You now have one package with two nodes. `onex node status_check` answers whether a service is up, and `onex node gated_delegate` sends a task only when it is. Your normal delegation settings never changed, because the demo settings lived only in the temporary directory you just deleted.

Next, point the check at your own status API, as section 4 of [the first guide](build-an-extension-effect-node.md) describes. Then run `onex node gated_delegate` with `ACME_STATUS_URL` set to that API and without the `HOME` override, so that delegation uses the models from your own settings. The [Delegation quickstart](onex-plugin-quickstart.md) sets those up.

The example folder carries this check as a script, [`check-delegate-composition.sh`](examples/acme-status/check-delegate-composition.sh). Unlike this step, it also runs `onex delegate` alone and the failed check from the installed wheel. CI runs it, and CI also runs this page's own commands from an empty directory. You do not need the script to follow this guide.

---

## Where to go next

- [Connect your first service to OmniNode](build-an-extension-effect-node.md): the extension this guide builds on, and the sidebar on `onex plugins install`.
- [Delegation quickstart](onex-plugin-quickstart.md): try delegation with no code.
- [Handler Authoring Guide](handler-authoring-guide.md): the handler on its own.
