---
type: guide
status: draft
date: "2026-12-07"
title: "Build an extension: an effect node and its adapter"
topics: [extension, effect, node, adapter, protocol, packaging, onex]
refs:
  - guides/handler-authoring-guide.md
  - guides/getting-started-local.md
  - guides/omnibase-core-first-node.md
  - guides/onex-effect-boundary.md
summary: "For a developer who has installed OmniNode and wants to add a capability. Build one effect node from an empty package to a passing test, add a new kind of dependency by writing its protocol and then its adapter, package it, install it, and avoid the common mistakes."
---

# Build an extension: an effect node and its adapter

This guide is for a developer who has installed OmniNode and wants to add a capability of their own: talk to a service OmniNode does not know yet, and make that call a node anyone can run with the `onex` command.

You do not need an OmniNode account, a message broker or a database. Everything here runs on your own computer.

The files below were built and run against `omninode-onex` 0.0.3, which installs `omnibase-core` 0.47.90, on CPython 3.12 on macOS. The scaffold, `onex validate`, the `onex node` runs, the dry-run install check and every error text in section 6 are copied from those runs. The test bodies were executed by calling them directly. The `pytest` and `uv build` lines are the standard commands and their output is not reproduced here. Anything that is not built yet is marked **coming**.

The example is a small extension called `acme-status`. It asks a status service how a named service is doing and reports one verdict. It has one effect node, one new protocol and two adapters for that protocol.

Two shorter guides cover the parts this one builds on: the [Handler Authoring Guide](handler-authoring-guide.md) for the handler on its own, and [Building on the ONEX runtime](getting-started-local.md) for what the local runtime is.

---

## 1. What an effect node is

A node is one unit of work with a typed input, a typed output and a `contract.yaml` that says what it is. There are four kinds. A **compute** node transforms data in memory. It does no input or output, so the same input always gives the same output. A **reducer** folds a stream of events into state. An **orchestrator** decides which other nodes run, and in what order.

An **effect** node is the one that touches the outside world: a file, a database, an HTTP call, a command. All the side effects of your extension belong in effect nodes, and the other kinds stay pure. That is why an extension that connects to a new service is, almost always, an effect node. If your code only reshapes data it already has, write a compute node instead. The scaffold accepts all four kinds: `onex new node NAME --type effect|compute|reducer|orchestrator`.

---

## 2. Build one effect node

### 2.1 Install and scaffold

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python omninode-onex pytest
.venv/bin/onex init acme-status
cd acme-status
../.venv/bin/onex new node status-check --type effect
```

Install `omninode-onex`, not `omnibase-core` alone. Only `omninode-onex` gives you the `onex` command.

`onex init` writes a `pyproject.toml`, a `src/acme_status/` package, a `tests/` folder and an empty `contracts/` folder. `onex new node` writes the node:

```text
src/acme_status/nodes/status_check/
  contract.yaml
  node_status_check_effect.py
  handlers/handler_status_check.py
  models/model_status_check_input.py
  models/model_status_check_output.py
```

The scaffold already runs end to end and returns an empty answer. You replace the pieces below one at a time.

### 2.2 The typed input and output

One class per file. Both are frozen, and both forbid unknown fields, so a typo in a payload is an error and not silent data loss.

```python
# models/model_status_check_input.py
from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusCheckInput"]


class ModelStatusCheckInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1, description="Name of the service to check")
```

```python
# models/model_status_check_output.py
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusCheckOutput"]


class ModelStatusCheckOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    state: Literal["up", "degraded", "down"]
    healthy: bool = Field(description="True only when the state is up")
    detail: str = ""
```

### 2.3 The contract

The scaffold's `contract.yaml` is the starting point. These are the parts that matter, with the two declarations this extension adds at the end.

```yaml
name: status_check
node_type: EFFECT_GENERIC
contract_version: {major: 1, minor: 0, patch: 0}
node_version: {major: 0, minor: 1, patch: 0}

# Inputs and outputs: dotted paths to the typed models.
input_model: acme_status.nodes.status_check.models.model_status_check_input.ModelStatusCheckInput
output_model: acme_status.nodes.status_check.models.model_status_check_output.ModelStatusCheckOutput

# Which class handles the request. Keep both entries pointing at the same class.
handler:
  module: acme_status.nodes.status_check.handlers.handler_status_check
  class: HandlerStatusCheck
  input_model: acme_status.nodes.status_check.models.model_status_check_input.ModelStatusCheckInput
handler_routing:
  default_handler: acme_status.nodes.status_check.handlers.handler_status_check:HandlerStatusCheck

# The completion topic, and the topics the node listens and publishes on.
terminal_event: onex.evt.acme_status.status_check-completed.v1
event_bus:
  subscribe_topics:
    - onex.cmd.acme_status.status_check-requested.v1
  publish_topics:
    - onex.evt.acme_status.status_check-completed.v1

descriptor:
  node_archetype: effect
  purity: impure
  runtime_profiles: [effects]
  idempotent: false
  timeout_ms: 30000

# The dependencies this node declares.
required_env:
  - name: ACME_STATUS_URL
    description: Base URL of the status service; no default
handler_dependencies:
  - acme_status.protocols.protocol_status_source.ProtocolStatusSource
```

Read it in four groups.

- **Inputs and outputs.** `input_model` and `output_model` name the typed models. The runtime builds the input from your JSON and refuses what does not fit.
- **Topics.** Commands come in on `subscribe_topics`. The result goes out on `publish_topics`. `terminal_event` is the topic the runtime treats as "done". Topic names follow `onex.cmd.<package>.<name>.v1` for commands and `onex.evt.<package>.<name>.v1` for events.
- **The handler.** `handler` and `handler_routing.default_handler` both name your class.
- **The dependencies.** `required_env` lists environment variables the node reads, with no hidden default. `handler_dependencies` lists the protocols the handler needs. Section 3 builds that protocol.

The [Handler Authoring Guide](handler-authoring-guide.md) explains the binding in more depth. The public `node_transcript_read_effect` node in [omnimarket](https://github.com/OmniNode-ai/omnimarket/tree/v0.4.340/src/omnimarket/nodes/node_transcript_read_effect) is a small, real effect node with the same shape. It declares a required environment variable and reads a file under it. Its [test file](https://github.com/OmniNode-ai/omnimarket/blob/v0.4.340/tests/nodes/node_transcript_read_effect/test_read.py) has a known good request, a refused path and a check on its own contract.

The `contract.yaml` must carry `name` and `contract_version`. Section 6 shows the error when one is missing.

### 2.4 The handler

The handler is where the work happens. It has one entry point, `handle`, takes the typed input and returns the typed output. It never sees an event envelope. The runtime wraps and unwraps that for you.

```python
# handlers/handler_status_check.py
import os

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.nodes.status_check.models.model_status_check_output import (
    ModelStatusCheckOutput,
)
from acme_status.protocols.protocol_status_source import ProtocolStatusSource
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

__all__ = ["HandlerStatusCheck"]

STATUS_URL_ENV = "ACME_STATUS_URL"


class HandlerStatusCheck:
    def __init__(self, source: ProtocolStatusSource | None = None) -> None:
        if source is None:
            url = os.environ.get(STATUS_URL_ENV, "")
            if not url:
                raise ModelOnexError(
                    error_code=EnumCoreErrorCode.CONFIGURATION_ERROR,
                    message=f"{STATUS_URL_ENV} is not set",
                )
            source = AdapterStatusSourceHttp(url)
        self._source = source

    def handle(self, request: ModelStatusCheckInput) -> ModelStatusCheckOutput:
        status = self._source.get_status(request.service)
        return ModelStatusCheckOutput(
            service=status.service,
            state=status.state,
            healthy=status.state == "up",
            detail=status.detail,
        )
```

Two rules this handler follows.

- **The dependency comes in through the constructor.** A test passes its own source. The local runtime builds the handler with no arguments, so every constructor argument needs a default. The only two names the local runtime fills in for you are `state_root` and `event_bus`. Anything else, you build yourself, as the `if source is None` branch does.
- **No secrets in code, no hidden defaults.** The URL comes from the environment. If it is missing, the handler says so, and does not guess.

The handler asks a source for a status. It does not know whether the source is a real service or a dict. That is the point of the protocol in section 3.

### 2.5 Registration, so the runtime finds it

The runtime finds your node through a Python entry point in `pyproject.toml`. The scaffold leaves a comment where it goes. Put the node's name on the left and its package on the right:

```toml
[project.entry-points."onex.nodes"]
status_check = "acme_status.nodes.status_check"
```

The right side is the package that holds `contract.yaml`. The contract has to sit in that package, next to its `__init__.py`.

Install your project into the same virtual environment, in editable form, so changes show up at once:

```bash
uv pip install --python ../.venv/bin/python -e .
```

Entry points are read when you install. If you edit them later, run the install again.

### 2.6 The test: one known good input, one known bad input

A handler is an ordinary class. Build the request, call `handle`, check the answer. No runtime, no network.

```python
# tests/test_status_check_handler.py
import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_memory import (
    AdapterStatusSourceMemory,
)
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)

SOURCE = AdapterStatusSourceMemory(
    {"billing": ModelStatusReport(service="billing", state="up")}
)


def test_known_service_reports_healthy() -> None:
    out = HandlerStatusCheck(source=SOURCE).handle(
        ModelStatusCheckInput(service="billing")
    )
    assert (out.state, out.healthy) == ("up", True)


def test_unknown_service_raises_not_found() -> None:
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="nope"))
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND


def test_empty_service_is_rejected_at_the_model() -> None:
    with pytest.raises(ValueError):
        ModelStatusCheckInput(service="")
```

The good input is `billing`. The bad inputs are an unknown service, which the handler turns into a typed `NOT_FOUND` error, and an empty name, which the model refuses before the handler runs. Run them:

```bash
../.venv/bin/python -m pytest tests -q
```

### 2.7 Check the contract and run it with `onex`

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

Then run the node by its entry-point name. You need a status service for it to ask. For a first try, this short stand-in serves one known service:

```python
# fake_status_server.py
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

STATUSES = {"billing": {"service": "billing", "state": "up", "detail": ""}}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        name = self.path.removeprefix("/status/")
        body = STATUSES.get(name)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(json.dumps(body or {}).encode())


HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
```

Start it in one terminal with `../.venv/bin/python fake_status_server.py`. In another:

```bash
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 ../.venv/bin/onex node status_check --input input.json
```

The run ends with `RuntimeLocal: result=completed`, exit code 0, and writes `.onex_state/workflow_result.json`. The handler's answer is in it:

```json
"handler_result": {
  "service": "billing",
  "state": "up",
  "healthy": true,
  "detail": ""
}
```

You will also see a line that starts `RuntimeLocal DEGRADED BUS`. That is expected here. It says no bus was declared, so the local runtime used an in-memory bus and the events went nowhere recorded. Your node ran. The line is about the transport.

Exit codes of `onex node`: 0 for completed, 1 for failed or timed out, 2 for a result with no terminal event. `onex node --help` lists the rest, including `--output receipt` for one typed JSON result on standard output.

---

## 3. A new kind of dependency: protocol first, then adapter

Your handler needs something from outside: here, "a place that tells me a service's status". Do not let the handler call one vendor's API directly. Write down what you need as a protocol, then write one adapter per vendor. The handler depends on the protocol, and swapping the vendor never touches the handler.

### 3.1 The protocol

A protocol is a `typing.Protocol` class. Give it a name that starts with `Protocol`, in a file that starts with `protocol_`. One method per thing the handler asks for.

```python
# protocols/protocol_status_source.py
from typing import Protocol, runtime_checkable

from acme_status.models.model_status_report import ModelStatusReport


@runtime_checkable
class ProtocolStatusSource(Protocol):
    """Ask a status service how one named service is doing.

    An implementation raises ModelOnexError and nothing else:
    NOT_FOUND when the source has never heard of the service,
    NETWORK_ERROR when the source cannot be reached and
    OPERATION_FAILED when it answers with something unusable.
    """

    def get_status(self, service: str) -> ModelStatusReport:
        """Return the current status of ``service``."""
        ...
```

Four decisions are in those few lines. Settle them before you write any adapter.

1. **Name.** `ProtocolStatusSource`, named for the role and not for a vendor.
2. **Methods.** Only what the handler needs. Here, one.
3. **Typed models.** The method takes and returns typed models, never a bare dict. This one returns the frozen model below.
4. **Errors.** The protocol's docstring says which errors an implementation may raise, and which `EnumCoreErrorCode` each one uses. This is part of the contract. A handler can then rely on it.

```python
# models/model_status_report.py
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ModelStatusReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    state: Literal["up", "degraded", "down"]
    detail: str = ""
```

The error codes used here are real members of `EnumCoreErrorCode`: `NOT_FOUND`, `NETWORK_ERROR`, `OPERATION_FAILED`, `CONFIGURATION_ERROR`, `TIMEOUT_ERROR`, `AUTHENTICATION_ERROR` and `RATE_LIMIT_ERROR` among others. Read the enum for the full list.

**Registration.** For a protocol that lives in your own package there is nothing to register. You do two things. First, name it in the node's `handler_dependencies`, by its dotted path, as in section 2.3. Second, import it where you use it. Putting a protocol into the shared protocol package that OmniNode itself publishes is **coming** as a documented route for outside contributors. The shared package holds ready-made protocols, such as a clock, that you can reuse today.

### 3.2 The adapters

An adapter is a class that implements the protocol for one vendor. There are two here. The in-memory adapter is for tests and demos. The HTTP adapter talks to a real service.

```python
# adapters/adapter_status_source_memory.py
from collections.abc import Mapping

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.models.model_status_report import ModelStatusReport


class AdapterStatusSourceMemory:
    def __init__(self, statuses: Mapping[str, ModelStatusReport]) -> None:
        self._statuses = dict(statuses)

    def get_status(self, service: str) -> ModelStatusReport:
        try:
            return self._statuses[service]
        except KeyError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.NOT_FOUND,
                message="the status source does not know this service",
                service=service,
            ) from exc
```

```python
# adapters/adapter_status_source_http.py  (GET <base_url>/status/<service>)
import json
import urllib.error
import urllib.parse
import urllib.request

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from pydantic import ValidationError

from acme_status.models.model_status_report import ModelStatusReport


class AdapterStatusSourceHttp:
    def __init__(self, base_url: str, timeout_seconds: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    def get_status(self, service: str) -> ModelStatusReport:
        url = f"{self._base_url}/status/{urllib.parse.quote(service, safe='')}"
        try:
            with urllib.request.urlopen(url, timeout=self._timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ModelOnexError(
                    error_code=EnumCoreErrorCode.NOT_FOUND,
                    message="the status source does not know this service",
                    service=service,
                ) from exc
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered with an error",
                service=service,
                    http_status=exc.code,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.NETWORK_ERROR,
                message="the status source cannot be reached",
                service=service,
            ) from exc
        try:
            return ModelStatusReport.model_validate(json.loads(body))
        except (ValueError, ValidationError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered with something unusable",
                service=service,
            ) from exc
```

Both adapters follow the same rules, and these rules are what make an adapter replaceable.

- **Translate every vendor failure into the protocol's errors.** No `HTTPError` and no `KeyError` leaves an adapter. Chain the original with `from exc`, so the cause is kept.
- **Return the typed model, never the vendor's raw reply.** A reply that does not fit the model is an `OPERATION_FAILED`, not a crash later.
- **Pass context as keyword arguments.** `ModelOnexError` takes extra keywords (`service=service`) as its context. Do not wrap them in a `context=` dict, which would nest them one level down.
- **Keep secrets and addresses out of the code.** The adapter takes its address as an argument. The handler read it from the environment.
- **Put no vendor type in the protocol.** If the protocol mentions a vendor's class, you have written a wrapper and not a protocol.

### 3.3 The first test every implementation must pass

Write one test file against the protocol, and run every adapter through it. A new adapter is accepted when it passes the same tests as the others. This file is the specification of the protocol, in code.

```python
# tests/test_status_source_contract.py  (shortened; the full file also starts a
# local HTTP server for the "http" case and uses a free port)
@pytest.fixture(params=["memory", "http"])
def source(request: pytest.FixtureRequest) -> ProtocolStatusSource:
    if request.param == "memory":
        return AdapterStatusSourceMemory({"billing": KNOWN})
    return request.getfixturevalue("http_source")


def test_satisfies_the_protocol(source: ProtocolStatusSource) -> None:
    assert isinstance(source, ProtocolStatusSource)


def test_known_service_returns_its_report(source: ProtocolStatusSource) -> None:
    assert source.get_status("billing") == KNOWN


def test_unknown_service_raises_not_found(source: ProtocolStatusSource) -> None:
    with pytest.raises(ModelOnexError) as raised:
        source.get_status("nope")
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND


def test_unreachable_source_raises_network_error() -> None:
    dead = AdapterStatusSourceHttp("http://127.0.0.1:9", timeout_seconds=0.5)
    with pytest.raises(ModelOnexError) as raised:
        dead.get_status("billing")
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR
```

The `KNOWN` value is a `ModelStatusReport` for `billing`, and the HTTP fixture serves it from a server on `127.0.0.1` with a free port. Add a third adapter, for a different vendor, by adding its name to `params`. If it passes, the handler works with it unchanged.

### 3.4 Choosing the adapter at run time

On the local runtime, the handler picks its adapter in its own constructor, from the environment, as in section 2.4. That is the supported route today.

**Coming:** choosing the adapter from a deployment setting, so the same node runs against a different vendor with no code change. The contract field `handler_dependencies` already exists for this. A runtime that has a settings overlay binds each listed protocol to an implementation, and refuses the contract with `DEPENDENCY_UNBOUND` when one is missing. The local `onex node` run does not bind them. It started the node with the field present and used the constructor.

---

## 4. Package it, install it, run it

### 4.1 The package

The scaffold's `pyproject.toml` is already a package. The parts to set before you share it:

```toml
[project]
name = "acme-status"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "omnibase-core>=0.47.90,<0.48",
]

[project.entry-points."onex.nodes"]
status_check = "acme_status.nodes.status_check"

[tool.hatch.build.targets.wheel]
packages = ["src/acme_status"]
```

- **Version your package.** `version` follows semantic versioning. A new field in an output model is a minor release. Removing or renaming a field, or changing a topic name, is a major release, because other nodes depend on those names.
- **Version your contract.** `contract_version` and `node_version` in `contract.yaml` are separate numbers, and they are structured, `{major, minor, patch}`, not strings. Raise `contract_version` when the shape of the input, the output or the topics changes.
- **Pin the range you tested.** The scaffold writes an unpinned `omnibase-core`. Replace it with the range you ran your tests against. Here that is the 0.47 line.
- **Ship the contract.** The wheel must contain `contract.yaml`, and it must sit in the package named by the entry point. Check that with the install below, not by eye.

Build with `uv build`. It writes a wheel into `dist/`.

### 4.2 Check an installed package before you trust it

`onex plugins install` installs a package from the Python package index into your current virtual environment, then validates the contract of every node the package advertises. On a failed validation it uninstalls the package again. With `--dry-run` it skips the install and validates what is already there:

```bash
../.venv/bin/onex plugins install --dry-run acme-status
```

```text
Validated: status_check v?

Dry run complete for acme-status
  Node: status_check
```

The `v?` is not a fault in your package. It reads a `version` key your contract does not have.

A real install, without `--dry-run`, also ends with an error for a package like this one. `onex plugins` expects the package to declare an `onex.setup` capability, which a plain node extension does not, so the command reports that the package was installed and no plugin was enabled. The node is installed and runs. Use `uv pip install` (section 4.3) for a node extension, and keep `--dry-run` as the contract check.

A real install, without `--dry-run`, refuses a package that has no `onex-signature` in its metadata, unless you pass `--allow-unsigned`. How to produce that signature is **coming**. Until then, an outside package installs only with `--allow-unsigned`, and the command warns that it is unsigned.

### 4.3 How a user gets it and runs it

A user installs your package next to `omninode-onex` in the same environment, sets the settings your contract named, and runs the node by name:

```bash
uv pip install --python .venv/bin/python acme-status
ACME_STATUS_URL=https://status.example.test .venv/bin/onex node status_check --input input.json
```

There is no separate switch to turn one node on. A node is available when its package is installed and advertises the entry point, and it is gone when the package is uninstalled. `onex plugins enable` and `disable` manage capability plugins, and do not toggle individual nodes. A per-node on and off switch for extensions, a listing of installed extension nodes with their versions, and a shared place to publish an extension to are all **coming**.

Today, the way to see what a package contributes is the entry-point list:

```bash
.venv/bin/python -c "from importlib.metadata import entry_points; print(sorted(e.name for e in entry_points(group='onex.nodes') if e.dist.name == 'acme-status'))"
```

---

## 5. What is not built yet

| What | State |
|---|---|
| Choosing an adapter from a deployment setting for your node | **Coming.** The contract field exists. The local run does not bind it. |
| A documented route to put your protocol into the shared protocol package | **Coming.** |
| Signing a package so `onex plugins install` accepts it without `--allow-unsigned` | **Coming.** |
| A per-node on and off switch, and an installed-extension listing with versions | **Coming.** |
| A shared place to publish an extension | **Coming.** |
| An error message from a failed handler on the `onex node` run | **Coming.** Today the run says only that it failed. See mistake 6. |

---

## 6. Common mistakes

Each one is a real run. The text after "You see" is what the tool printed.

### 1. The node name is not found

You added a node and forgot the entry point, or you added it and did not install again.

You see:

```text
Error: Unknown node 'status_check': no installed distribution advertises 'status_check' in the 'onex.nodes' entry-point group, so the contract that owns it cannot be read. Advertised: ...
```

Fix: add the line under `[project.entry-points."onex.nodes"]`, then run `uv pip install -e .` again.

### 2. The handler path in the contract is wrong

You see:

```text
RuntimeLocal: Failed to resolve handler acme_status.nodes.status_check.handlers.handler_status_chek.HandlerStatusCheck: No module named 'acme_status.nodes.status_check.handlers.handler_status_chek'
```

Fix: make `handler.module`, `handler.class` and `handler_routing.default_handler` match the real file and class.

### 3. The input has a field the model does not know

You see:

```text
1 validation error for ModelStatusCheckInput
  Extra inputs are not permitted [type=extra_forbidden, input_value=1, input_type=int]
```

Fix: send only the fields in the input model. Leave `extra="forbid"` on. It is what catches the typo.

### 4. The input breaks a rule of the model

You see:

```text
service
  String should have at least 1 character [type=string_too_short, input_value='', input_type=str]
```

Fix: send a valid value. The handler never ran, which is what you want from a typed model.

### 5. The contract is missing a required field

You see, from `onex plugins install --dry-run`:

```text
Error: contract.yaml at .../status_check/contract.yaml failed model validation: 1 validation error for ModelYamlContract
contract_version
  Field required [type=missing, ...]
```

Running `onex validate .` on the same project ends with `[FAIL] contracts` and `Validation failures detected.` Fix: add `contract_version: {major: 1, minor: 0, patch: 0}`. Every contract also needs a `name`.

### 6. The run fails and does not say why

A handler that raises, for example because `ACME_STATUS_URL` is not set, or because the source says `NOT_FOUND`, ends the `onex node` run with exit code 1. In the default mode you see only:

```json
{
  "error_type": "SkillRoutingError",
  "message": "Node 'status_check' run did not complete (result=failed).",
  "node_id": "status_check",
  "result": "failed"
}
```

and `RuntimeLocal: result=failed` in the log. The handler's own message is not shown in 0.0.3, with or without `--verbose`. Fix: reproduce the call in a unit test or a Python shell, where the typed `ModelOnexError` is raised with its code and message. This is why section 2.6 tests the failure cases. A clearer error from the run is **coming**.

### 7. The handler needs a constructor argument the runtime cannot give

The local runtime builds your handler with no arguments, apart from `state_root` and `event_bus`. A required argument of any other name means the handler cannot be built. Give every other argument a default, and build the real dependency inside the constructor, as the handler in section 2.4 does.

### 8. A class name trips the naming advisory

`onex validate` still ends with `All validations passed!`, and prints one advisory line under `[PASS] patterns`:

```text
- src/acme_status/models/model_status_report.py: Line 12: Class name 'ModelServiceStatus' contains anti-pattern 'Service' - use specific domain terminology
```

This was the first name of the report model in this guide. Rename it to say what the thing is. Here, `ModelStatusReport`.

### 9. Only `omnibase-core` is installed

Installing `omnibase-core` on its own gives you the library and no `onex` command. Install `omninode-onex`.

### 10. Writing the older envelope shape

A handler named `execute` that takes an envelope is the older shape. It runs, and `onex validate` prints an advisory about the generic name. Take the typed request, return the typed response, and name the method `handle`. The [Handler Authoring Guide](handler-authoring-guide.md#common-mistakes) shows the before and after.

---

## Where to go next

- [Handler Authoring Guide](handler-authoring-guide.md): the handler on its own, with a file-writing effect.
- [Build Your First Node](omnibase-core-first-node.md): a compute node from scratch.
- [Effect Boundary Guide](onex-effect-boundary.md): marking and testing the non-deterministic parts of an effect.
- [Building on the ONEX runtime](getting-started-local.md): what the local runtime does, and how to read its results.
