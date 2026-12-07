---
type: guide
status: draft
date: "2026-12-07"
title: "Connect your first service to OmniNode"
topics: [extension, effect, node, adapter, protocol, packaging, onex]
refs:
  - guides/handler-authoring-guide.md
  - guides/getting-started-local.md
  - guides/omnibase-core-first-node.md
  - guides/onex-effect-boundary.md
  - guides/onex-plugin-quickstart.md
summary: "For a developer who asks how to connect their service to OmniNode. Follow one request from the onex command to a local status service and back, build the extension file by file with tests at each step, then build the wheel, install it in a fresh environment and run the check from outside the source directory. Last, wrap the existing delegation workflow so a delegated task runs only when the check says the service is healthy."
---

# Connect your first service to OmniNode

You'll give OmniNode the name `billing`. Your extension will ask a local status service how `billing` is doing and return its answer. You don't need a cloud account, a model, or a real service to try it.

This guide is for a developer who asks "How do I connect our service?". If you want to try Delegation, start with the [Delegation quickstart](onex-plugin-quickstart.md) instead. It needs no code.

The complete example is the folder [`examples/acme-status`](examples/acme-status/). Every code block below is one of its files, linked above the block, in the order you create them. CI runs the same `pytest` command you run in step 9, and builds, installs and runs the wheel the way step 12 does. Section 4 then runs your check as a step inside the delegation workflow you already use, with a stand-in model; CI runs that too, the way step 21 does.

The files were built and run against `omninode-onex` 0.0.3, which installs `omnibase-core` 0.47.90, on CPython 3.12. The command outputs in steps 9 to 12 were copied from a run of this page from an empty directory. The sidebar and the common-mistakes texts are from earlier runs of the same install. Anything that is not built yet is marked **coming**.

---

## 1. One request, there and back

You ask OmniNode about `billing`. The request goes down through three pieces of your extension to a status service, and the answer comes back up the same way.

```text
onex asks about billing -> handler calls adapter -> adapter asks status service
status service replies up -> adapter checks the reply -> handler returns healthy: true
```

At the end of this guide, that trip ends with this answer:

```json
{
  "service": "billing",
  "state": "up",
  "healthy": true,
  "detail": ""
}
```

Each piece has one job.

- The **contract** (`contract.yaml`) is the node's description: its name, its typed input and output, the handler that answers, and the setting it needs. `onex` reads it to find your code.
- The **handler** answers one request. It takes the typed input, asks for a status and returns the typed output. It never knows whether the status came from a real service.
- The **protocol** is the handler's written-down need: "a place that tells me a service's status". It names no vendor.
- The **adapter** is the code that fills that need for one status service. It sends the question, checks the reply and turns every failure into one of the protocol's errors.

A check can end two ways, and they are not the same.

| What happened | What it is | What you get |
|---|---|---|
| "billing is down" | A successful check with a negative answer. The status service answered. | The run completes, exit code 0, and `healthy` is `false`. |
| "I couldn't reach the status service" | A failed check. Nobody answered. | The handler raises an error, and the run ends with exit code 1. |

Keep that table in mind. Step 7 tests both rows, and step 11 runs both.

**Swapping the adapter, as it works today.** In tests, you supply the in-memory adapter. From the command line, this example uses HTTP. Choosing a different adapter through deployment settings isn't supported by the local runner yet. The handler builds the HTTP adapter itself, and the `ACME_STATUS_URL` setting changes the address it talks to, not which adapter it is. Section 7 comes back to this.

A word on the kinds of node, because you will see them named. A **compute** node transforms data in memory and does no input or output. A **reducer** folds a stream of events into state. An **orchestrator** decides which other nodes run. An **effect** node touches the outside world: a file, a database, an HTTP call. Connecting to a new service is, almost always, an effect node, and that is what you build here. `onex new node NAME --type effect|compute|reducer|orchestrator` scaffolds any of the four.

---

## 2. Set up

You need Python 3.12 and [`uv`](https://docs.astral.sh/uv/). Start in an empty directory.

```bash
mkdir acme && cd acme
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install omninode-onex pytest
onex init acme-status
cd acme-status
onex new node status-check --type effect
mkdir -p src/acme_status/{models,protocols,adapters}
touch src/acme_status/{models,protocols,adapters}/__init__.py
```

Install `omninode-onex`, not `omnibase-core` alone. Only `omninode-onex` gives you the `onex` command. Every command from here on runs inside `acme-status` with the environment active.

`onex new node` writes a working node that returns an empty answer. The steps below replace its files one at a time and add a few of your own. Leave `node_status_check_effect.py` alone. This extension does not use it.

The two `touch` lines make `models`, `protocols` and `adapters` packages, so they are packaged into the wheel.

---

## 3. Build it in order

### Step 1. The shared model

The status service answers with one report. One class per file. Models are frozen and forbid unknown fields, so a typo in a payload is an error and not silent data loss.

File: [`src/acme_status/models/model_status_report.py`](examples/acme-status/src/acme_status/models/model_status_report.py)

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusReport"]


class ModelStatusReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    state: Literal["up", "degraded", "down"]
    detail: str = ""
```

### Step 2. The node's input and output

These replace the scaffold's two model files. The input is what you send. The output is what comes back.

File: [`src/acme_status/nodes/status_check/models/model_status_check_input.py`](examples/acme-status/src/acme_status/nodes/status_check/models/model_status_check_input.py)

```python
from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusCheckInput"]


class ModelStatusCheckInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1, description="Name of the service to check")
```

File: [`src/acme_status/nodes/status_check/models/model_status_check_output.py`](examples/acme-status/src/acme_status/nodes/status_check/models/model_status_check_output.py)

```python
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

### Step 3. The protocol

Your handler needs something from outside: "a place that tells me a service's status". Do not let the handler call one vendor's API directly. Write down what you need as a protocol. A protocol is a `typing.Protocol` class, named `Protocol...`, in a file named `protocol_...`.

File: [`src/acme_status/protocols/protocol_status_source.py`](examples/acme-status/src/acme_status/protocols/protocol_status_source.py)

```python
from typing import Protocol, runtime_checkable

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["ProtocolStatusSource"]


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

Four decisions are in those lines. Settle them before you write an adapter.

1. **Name.** `ProtocolStatusSource`, named for the role and not for a vendor.
2. **Methods.** Only what the handler needs. Here, one.
3. **Typed models.** The method takes and returns typed models, never a bare dict.
4. **Errors.** The docstring says which errors an implementation may raise, and which `EnumCoreErrorCode` each one uses. A handler can then rely on it. The codes are real members of that enum, among them `NOT_FOUND`, `NETWORK_ERROR`, `OPERATION_FAILED`, `CONFIGURATION_ERROR`, `TIMEOUT_ERROR`, `AUTHENTICATION_ERROR` and `RATE_LIMIT_ERROR`.

A protocol in your own package needs no registration. The handler's contract names it, and the code imports it.

### Step 4. The in-memory adapter

An adapter implements the protocol for one source. This one holds the answers in a dict. It is for tests and demos.

File: [`src/acme_status/adapters/adapter_status_source_memory.py`](examples/acme-status/src/acme_status/adapters/adapter_status_source_memory.py)

```python
from collections.abc import Mapping

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["AdapterStatusSourceMemory"]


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

### Step 5. The HTTP adapter and a local status service

The HTTP adapter does the real trip: it sends `GET <base_url>/status/<service>`, checks the reply and returns the typed report.

File: [`src/acme_status/adapters/adapter_status_source_http.py`](examples/acme-status/src/acme_status/adapters/adapter_status_source_http.py)

```python
import json
import urllib.error
import urllib.parse
import urllib.request

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from pydantic import ValidationError

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["AdapterStatusSourceHttp"]


class AdapterStatusSourceHttp:
    """GET <base_url>/status/<service>"""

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
- **Keep secrets and addresses out of the code.** The adapter takes its address as an argument.
- **Put no vendor type in the protocol.** If the protocol mentions a vendor's class, you have written a wrapper and not a protocol.

You also need something for the HTTP adapter to ask. This is a stand-in, not a real service. It knows two services: `billing` is up and `checkout` is down.

File: [`src/acme_status/local_status_service.py`](examples/acme-status/src/acme_status/local_status_service.py)

```python
"""A tiny local status service to try acme-status against. It is not a real service.

Run it with:  python -m acme_status.local_status_service [port]
It answers GET /status/<service> for the two services below and 404 for any other.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

STATUSES = {
    "billing": {"service": "billing", "state": "up", "detail": ""},
    "checkout": {"service": "checkout", "state": "down", "detail": "database unreachable"},
}


class _StatusRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = STATUSES.get(self.path.removeprefix("/status/"))
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(json.dumps(body or {}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(port: int = 8765) -> HTTPServer:
    """Bind on 127.0.0.1. Port 0 picks a free port; read it from ``server_port``."""
    return HTTPServer(("127.0.0.1", port), _StatusRequestHandler)


if __name__ == "__main__":
    make_server(int(sys.argv[1]) if len(sys.argv) > 1 else 8765).serve_forever()
```

### Step 6. The first test every adapter must pass

One test file against the protocol, run through every adapter. A new adapter is accepted when it passes the same tests as the others. This file is the specification of the protocol, in code. The `http_source` fixture starts the local status service above on a free port.

File: [`tests/conftest.py`](examples/acme-status/tests/conftest.py)

```python
import threading
from collections.abc import Iterator

import pytest

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.local_status_service import make_server


@pytest.fixture
def http_source() -> Iterator[AdapterStatusSourceHttp]:
    server = make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()
```

File: [`tests/test_status_source_contract.py`](examples/acme-status/tests/test_status_source_contract.py)

```python
import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.protocols.protocol_status_source import ProtocolStatusSource

KNOWN = ModelStatusReport(service="billing", state="up")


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

To add an adapter for a different vendor later, add its name to `params` and make the `source` fixture return it. If it passes, the handler works with it unchanged.

### Step 7. The handler

The handler is where the work happens. It has one entry point, `handle`, takes the typed input and returns the typed output. It never sees an event envelope. The runtime wraps and unwraps that for you. This replaces the scaffold's handler file.

File: [`src/acme_status/nodes/status_check/handlers/handler_status_check.py`](examples/acme-status/src/acme_status/nodes/status_check/handlers/handler_status_check.py)

```python
import os

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.nodes.status_check.models.model_status_check_output import (
    ModelStatusCheckOutput,
)
from acme_status.protocols.protocol_status_source import ProtocolStatusSource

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

This is the first example where an adapter is chosen, so be exact about it. **In tests, you supply the in-memory adapter. From the command line, this example uses HTTP. Choosing a different adapter through deployment settings isn't supported by the local runner yet.** When `source` is `None`, the handler builds `AdapterStatusSourceHttp` itself, from `ACME_STATUS_URL`. A test passes `source=` and skips that branch.

Two rules this handler follows.

- **The dependency comes in through the constructor.** The local runtime builds the handler with no arguments, so every constructor argument needs a default. The only two names the local runtime fills in for you are `state_root` and `event_bus`. Anything else, you build yourself, as the `if source is None` branch does.
- **No secrets in code, no hidden defaults.** The address comes from the environment. If it is missing, the handler says so and does not guess.

Now the test that covers both rows of the table in section 1: a service that is down is a successful check, and an unreachable status service is a failed one.

File: [`tests/test_status_check_handler.py`](examples/acme-status/tests/test_status_check_handler.py)

```python
import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)

SOURCE = AdapterStatusSourceMemory(
    {
        "billing": ModelStatusReport(service="billing", state="up"),
        "checkout": ModelStatusReport(service="checkout", state="down", detail="database unreachable"),
    }
)


def test_billing_up_is_healthy() -> None:
    out = HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="billing"))
    assert (out.state, out.healthy) == ("up", True)


def test_a_service_that_is_down_is_a_successful_check_with_a_negative_answer() -> None:
    out = HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="checkout"))
    assert (out.state, out.healthy) == ("down", False)


def test_an_unknown_service_is_a_failed_check() -> None:
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="nope"))
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND


def test_an_unreachable_status_service_is_a_failed_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", "http://127.0.0.1:9")
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck().handle(ModelStatusCheckInput(service="billing"))
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_a_missing_address_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ACME_STATUS_URL", raising=False)
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert raised.value.error_code == EnumCoreErrorCode.CONFIGURATION_ERROR


def test_an_empty_service_name_is_rejected_by_the_model() -> None:
    with pytest.raises(ValueError):
        ModelStatusCheckInput(service="")
```

### Step 8. Compatibility: test the new output against the old consumer

Other nodes will read your output. Both output models here forbid unknown fields, so a consumer that holds the old model rejects an output with a new field in it. Add this test now, and keep it. When you change the output, you will edit it.

File: [`tests/test_output_compatibility.py`](examples/acme-status/tests/test_output_compatibility.py)

```python
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)


class ModelOutputAsTheOldConsumerReadsIt(BaseModel):
    """The 0.1.0 output model, as a consumer that has not upgraded still holds it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    state: Literal["up", "degraded", "down"]
    healthy: bool
    detail: str = ""


def _current_output() -> dict[str, object]:
    source = AdapterStatusSourceMemory({"billing": ModelStatusReport(service="billing", state="up")})
    out = HandlerStatusCheck(source=source).handle(ModelStatusCheckInput(service="billing"))
    return out.model_dump()


def test_the_current_output_is_readable_by_the_old_consumer() -> None:
    ModelOutputAsTheOldConsumerReadsIt.model_validate(_current_output())


def test_an_added_output_field_is_refused_by_the_old_consumer() -> None:
    with pytest.raises(ValidationError):
        ModelOutputAsTheOldConsumerReadsIt.model_validate({**_current_output(), "checked_at": "2026-12-07T00:00:00Z"})
```

The second test is the point. It shows an added field failing. Section 6 says what to do about it.

### Step 9. Run the tests

Run every test you have written. This is the command CI runs.

```bash
python -m pytest tests -q
```

```text
...............                                                          [100%]
15 passed in 1.03s
```

(`pytest` may print a deprecation warning from a plugin above that line. It is not about your code.)

### Step 10. The contract and the entry point

Now tell `onex` what your node is. Replace the scaffold's `contract.yaml`. The parts that matter are the typed models, the handler, the topics, and the two declarations at the end: the setting the node needs, and the protocol its handler depends on.

File: [`src/acme_status/nodes/status_check/contract.yaml`](examples/acme-status/src/acme_status/nodes/status_check/contract.yaml)

```yaml
name: status_check
node_type: EFFECT_GENERIC
contract_version: {major: 1, minor: 0, patch: 0}
node_version: {major: 0, minor: 1, patch: 0}

input_model: acme_status.nodes.status_check.models.model_status_check_input.ModelStatusCheckInput
output_model: acme_status.nodes.status_check.models.model_status_check_output.ModelStatusCheckOutput

handler:
  module: acme_status.nodes.status_check.handlers.handler_status_check
  class: HandlerStatusCheck
  input_model: acme_status.nodes.status_check.models.model_status_check_input.ModelStatusCheckInput
handler_routing:
  default_handler: acme_status.nodes.status_check.handlers.handler_status_check:HandlerStatusCheck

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

required_env:
  - name: ACME_STATUS_URL
    description: Base URL of the status service; no default
handler_dependencies:
  - acme_status.protocols.protocol_status_source.ProtocolStatusSource
```

Read it in four groups.

- **Inputs and outputs.** `input_model` and `output_model` name the typed models. The runtime builds the input from your JSON and refuses what does not fit.
- **Topics.** Commands come in on `subscribe_topics`. The result goes out on `publish_topics`. `terminal_event` is the topic the runtime treats as "done". Topic names follow `onex.cmd.<package>.<name>.v1` for commands and `onex.evt.<package>.<name>.v1` for events.
- **The handler.** `handler` and `handler_routing.default_handler` both name your class. Keep them pointing at the same one.
- **The dependencies.** `required_env` lists the environment variables the node reads, with no hidden default. `handler_dependencies` lists the protocols the handler needs.

The contract must carry `name` and `contract_version`. Section 8 shows the error when one is missing. The [Handler Authoring Guide](handler-authoring-guide.md) explains the binding in more depth. The public `node_transcript_read_effect` node in [omnimarket](https://github.com/OmniNode-ai/omnimarket/tree/v0.4.340/src/omnimarket/nodes/node_transcript_read_effect) is a small, real effect node with the same shape.

`onex` finds your node through a Python entry point in `pyproject.toml`. This also fixes the package settings you will ship in step 12, so replace the whole file. The entry point names the node on the left and the package that holds `contract.yaml` on the right.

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
]

[project.entry-points."onex.nodes"]
status_check = "acme_status.nodes.status_check"

[tool.hatch.build.targets.wheel]
packages = ["src/acme_status"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```

Install the project into the active environment in editable form, and check the contract:

```bash
uv pip install -e .
onex --verbose validate .
```

```text
Validating ....
  [PASS] architecture
       Files processed: 13
  [PASS] union-usage
       Files processed: 22
  [PASS] contracts
       Files processed: 1
  [PASS] patterns
       Files processed: 22
       Issues: 3
         - src/acme_status/local_status_service.py: Line 17: Class name '_StatusRequestHandler' contains anti-pattern 'Handler' - use specific domain terminology
         - src/acme_status/local_status_service.py: Line 17: Class name '_StatusRequestHandler' should use PascalCase
         - src/acme_status/local_status_service.py: Line 18: Function name 'do_GET' should use snake_case
All validations passed!
```

The three issues are advisories about the stand-in service, whose names come from Python's `http.server`. They do not fail the check. Entry points are read when you install, so if you edit them later, run the install again.

### Step 11. Run the whole trip

Start the local status service in one terminal, from `acme-status` with the environment active:

```bash
python -m acme_status.local_status_service
```

In a second terminal, in the same place, ask about `billing`:

```bash
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input input.json
```

The run ends with `RuntimeLocal: result=completed` and exit code 0, and writes `.onex_state/workflow_result.json`. The handler's answer is in it under `handler_result`:

```json
{
  "service": "billing",
  "state": "up",
  "healthy": true,
  "detail": ""
}
```

That is the trip from section 1. You will also see a line that starts `RuntimeLocal DEGRADED BUS`. That is expected here. It says no bus was declared, so the local runtime used an in-memory bus. Your node ran. The line is about the transport.

Now the two rows of the table. Ask about `checkout`, which the stand-in says is down:

```bash
echo '{"service": "checkout"}' > down.json
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input down.json
```

The run completes with exit code 0, and the answer is a negative one:

```json
{
  "service": "checkout",
  "state": "down",
  "healthy": false,
  "detail": "database unreachable"
}
```

Now stop the status service (Ctrl-C in its terminal) and ask about `billing` again:

```bash
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input input.json
```

The run ends with `RuntimeLocal: result=failed` and exit code 1, and prints only:

```json
{
  "error_type": "SkillRoutingError",
  "message": "Node 'status_check' run did not complete (result=failed).",
  "node_id": "status_check",
  "result": "failed"
}
```

The handler's own message, `the status source cannot be reached`, is not shown in 0.0.3, with or without `--verbose`. That is why step 7 tests the failure cases: a unit test shows the typed error. A clearer error from the run is **coming**.

Exit codes of `onex node`: 0 for completed, 1 for failed or timed out, 2 for a result with no terminal event. `onex node --help` lists the rest, including `--output receipt` for one typed JSON result on standard output.

### Step 12. Build the wheel, install it, and run it from somewhere else

Everything so far ran from your source directory, with your project installed in editable form. A teammate has none of that. This is the install a teammate performs: build the wheel, install that wheel next to `omninode-onex` in a fresh environment, and run the billing check from a directory that is not the source directory.

```bash
uv build --wheel
```

```text
Building wheel...
Successfully built dist/acme_status-0.1.0-py3-none-any.whl
```

Leave the source directory and make a fresh environment. Install the built file, not the name:

```bash
cd ..
uv venv --python 3.12 fresh-venv
uv pip install --python fresh-venv/bin/python acme-status/dist/acme_status-0.1.0-py3-none-any.whl omninode-onex
```

Run the billing check from an empty directory. The local status service ships in the wheel, so start it from the new environment:

```bash
mkdir elsewhere && cd elsewhere
../fresh-venv/bin/python -m acme_status.local_status_service &
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 ../fresh-venv/bin/onex node status_check --input input.json
kill %1
```

```text
RuntimeLocal: result=completed
```

`.onex_state/workflow_result.json` holds the same `healthy: true` answer as before, from a wheel installed in an environment that has never seen your source directory. The folder [`examples/acme-status`](examples/acme-status/) carries this as a script, [`check-wheel-install.sh`](examples/acme-status/check-wheel-install.sh), and CI runs it.

Your teammate now has what you built. There is no separate switch to turn one node on. A node is available when its package is installed and advertises the entry point, and it is gone when the package is uninstalled. To see what a package contributes, list its entry points:

```bash
python -c "from importlib.metadata import entry_points; print(sorted(e.name for e in entry_points(group='onex.nodes') if e.dist.name == 'acme-status'))"
```

---

## 4. Use your extension in an existing workflow

So far your node runs alone. Here it runs inside **delegation**, the workflow you already run with `onex delegate` after the [Delegation quickstart](onex-plugin-quickstart.md). A delegated task now starts with your status check. If the service is healthy, delegation runs. If it is not, delegation never starts.

### What is and is not possible today

Read this first. It decides how the rest of the section is built.

- **Delegation has no place to plug an extension in.** It has no list of steps you can add to, no hook before or after a task, no tool a task can call, and no provider or routing slot for your code. What shows this: its request refuses any field it does not know, its task types and acceptance criteria are fixed lists, and `onex delegate --help-all` lists no option that names a node. This was read at `omnimarket` 0.4.340.
- **What works today is wrapping.** You write your own orchestrator node. It runs your check, and then it calls the same delegation handler that `onex delegate` calls. The node you build here does exactly that.
- **The wrapper imports a class from `omnimarket`.** That class is not a documented, stable interface. The wrapper is pinned by the range of `omninode-onex` you install, and the script at the end of this section is the check that tells you when a newer version breaks it. The handler's own logic is tested without it, with a fake delegation.
- **The step list in the contract is a description today.** The local runner does not run it, and it does not check the names in it. A wrong node name there is not caught by `onex node`. A test in this section checks the names instead.
- **The check is not part of the delegation's own record.** The check and the answer are in your node's result file, `.onex_state/workflow_result.json`. The run folder with `receipt.json` is written by `onex delegate`, not by this node.
- **One nearby path exists and is not a fit.** `onex delegate --test-file` and `--named-test` grade a *code* answer by tests you supply, after the model has answered. They run in a sandbox the runner builds. They cannot call your node, and they grade the answer, not your service.
- **Not tried:** the container stack with a broker. Everything here ran in one process on one machine, with a stand-in model.

Whether delegation will one day accept an extension is not stated in anything this guide could find. Do not plan around it.

### One request, there and back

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

The ending depends on what the check says. The first two rows are the two rows from section 1, now with a second step behind them.

| What happens at the check | What the run does | You get |
|---|---|---|
| `billing` is up | Delegation runs. | Run completes, exit code 0. `healthy` true, `delegated` true, the answer. |
| `checkout` is down | Delegation never starts. A negative answer is still a successful check. | Run completes, exit code 0. `healthy` false, `delegated` false, no answer. |
| The status service cannot be reached | Your handler raises. Delegation never starts. | Run fails, exit code 1. No result. |
| Delegation cannot complete | The adapter raises. | Run fails, exit code 1. No result. |

A down service does not fail the run, because "do not delegate now" is an answer. An unreachable status service does fail it, because nobody answered.

### Step 13. What delegation gives back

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

The handler's written-down need, in the same way as the status source in step 3:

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

### Step 14. The adapter that calls delegation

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

### Step 15. The new node's input and output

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

### Step 16. The handler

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

### Step 17. Tests for both endings

The tests give the handler the in-memory status source from step 4 and a fake delegation that records what it is asked. Four tests cover the four rows of the table.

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

### Step 18. The contract and the entry point

The contract names the node, its models and its handler, the same way as step 10. The new part is `workflow_coordination`: it lists the two steps, your check first and the existing delegation workflow second.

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

Register the node. Add one line under the existing entry point:

Add to: [`pyproject.toml`](examples/acme-status/pyproject.toml)

```toml
gated_delegate = "acme_status.nodes.gated_delegate"
```

Entry points are read when you install, so install again, then run every test you have:

```bash
uv pip install -e .
python -m pytest tests -q
```

```text
....................                                                     [100%]
20 passed in 3.97s
```

That is the 15 tests from step 9 and five new ones.

### Step 19. A stand-in model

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

### Step 20. Run it

If you did the Delegation quickstart, your home folder already holds your own model settings, and the next commands would overwrite them. To keep them, use a scratch home folder. It lasts as long as this terminal. The folder sits next to your project, not in it, so `onex validate` does not read it.

```bash
mkdir -p ../scratch-home && export HOME="$(cd ../scratch-home && pwd)"
python -m acme_status.local_status_service &
python -m acme_status.local_model_service &
mkdir -p "$HOME/.omninode/delegation"
cp stand-in-model-overrides.txt "$HOME/.omninode/delegation/bifrost_overrides.yaml"
```

First run the existing workflow alone, to know it works on its own:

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

```bash
kill %1
onex node gated_delegate --input input.json
```

The run ends with `RuntimeLocal: result=failed` and exit code 1, and prints only the same `SkillRoutingError` as in step 11. Stop the stand-in model with `kill %2`. To get back to your own home folder, close this terminal.

### Step 21. Run it from a wheel, from elsewhere

The same check as step 12, for the new node. [`check-delegate-composition.sh`](examples/acme-status/check-delegate-composition.sh) builds the wheel, installs it next to `omninode-onex` in a fresh environment, starts both stand-ins, and from a directory that is not the source runs `onex delegate` alone, then the three runs above. It asserts the answers and the exit codes. It uses a scratch home folder, so it never touches yours. CI runs it.

```bash
./check-delegate-composition.sh
```

```text
gated delegation passed: healthy delegates, down stops, unreachable fails
```

---

## 5. Sidebar: `onex plugins install` and signing

You do not need this to ship the extension above. It covers the `onex plugins` command, which is a different route from `uv pip install`.

`onex plugins install` installs a package **from the Python package index by name** into your current environment, then validates the contract of every node the package advertises. On a failed validation it uninstalls the package again. It does not install a wheel file. With `--dry-run` it skips the install and validates what is already installed:

```bash
onex plugins install --dry-run acme-status
```

```text
Validated: status_check v?

Dry run complete for acme-status
  Node: status_check
```

The `v?` is not a fault in your package. It reads a `version` key your contract does not have.

A real install, without `--dry-run`, ends with an error for a package like this one. `onex plugins` expects the package to declare an `onex.setup` capability, which a plain node extension does not, so the command reports that the package was installed and no plugin was enabled. The node is installed and runs. Use `uv pip install` for a node extension, and keep `--dry-run` as a contract check.

A real install also refuses a package that has no `onex-signature` in its metadata, unless you pass `--allow-unsigned`. How to produce that signature is **coming**. Until then, an outside package installs through `onex plugins` only with `--allow-unsigned`, and the command warns that it is unsigned.

`onex plugins enable` and `disable` manage capability plugins, and do not toggle individual nodes.

---

## 6. Version it

- **Version your package.** `version` follows semantic versioning. Removing or renaming a field, or changing a topic name, is a major release, because other nodes depend on those names.
- **Adding an output field is not automatically a minor change.** Output models here forbid unknown fields, so a consumer that still holds the old model rejects the new output. Before you call a change compatible, test the new producer's output against the old consumer. That is what `test_an_added_output_field_is_refused_by_the_old_consumer` in step 8 shows: the old consumer refuses a payload with one extra key. If your test fails, either release it as a major version, or let the consumers upgrade first.
- **Version your contract.** `contract_version` and `node_version` in `contract.yaml` are separate numbers, and they are structured, `{major, minor, patch}`, not strings. Raise `contract_version` when the shape of the input, the output or the topics changes.
- **Pin the range you tested.** The scaffold writes an unpinned `omnibase-core`. Replace it with the range you ran your tests against, as step 10 does. Here that is the 0.47 line.
- **Ship the contract.** The wheel must contain `contract.yaml`, and it must sit in the package named by the entry point. Step 12 checks that by installing the wheel and running it, which is the check to trust.

---

## 7. What is not built yet

| What | State |
|---|---|
| Choosing an adapter from a deployment setting for your node | **Coming.** The contract field `handler_dependencies` exists, and a runtime that has a settings overlay binds each listed protocol to an implementation. The local `onex node` run does not bind them. It builds the handler with no arguments, and the handler builds its own adapter. |
| A documented route to put your protocol into the shared protocol package | **Coming.** The shared package holds ready-made protocols, such as a clock, that you can reuse today. |
| Signing a package so `onex plugins install` accepts it without `--allow-unsigned` | **Coming.** |
| A per-node on and off switch, and an installed-extension listing with versions | **Coming.** |
| A shared place to publish an extension | **Coming.** |
| A place in delegation for an extension: a step, a hook, a tool or a provider | **Not built.** Delegation takes none today, and this guide found no published plan for it. Section 4 wraps delegation in your own node instead. |
| A supported, documented way to call delegation from your own node | **Not built.** Section 4 imports a class from `omnimarket` that is not a stable interface. |
| The local runner running or checking the step list in an orchestrator's contract | **Not built.** On the local `onex node` run, the list is a description. |
| An error message from a failed handler on the `onex node` run | **Coming.** Today the run says only that it failed. See mistake 6. |

---

## 8. Common mistakes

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

A handler that raises, for example because `ACME_STATUS_URL` is not set, or because the status service cannot be reached, ends the `onex node` run with exit code 1. You see the `SkillRoutingError` shown in step 11 and nothing about the cause. Fix: reproduce the call in a unit test or a Python shell, where the typed `ModelOnexError` is raised with its code and message. A clearer error from the run is **coming**.

### 7. The handler needs a constructor argument the runtime cannot give

The local runtime builds your handler with no arguments, apart from `state_root` and `event_bus`. A required argument of any other name means the handler cannot be built. Give every other argument a default, and build the real dependency inside the constructor, as the handler in step 7 does.

### 8. A class name trips the naming advisory

`onex validate` still ends with `All validations passed!`, and prints advisory lines under `[PASS] patterns`, as step 10 shows. A name such as `ModelServiceStatus` contains the anti-pattern `Service` and is advised to say what the thing is. This guide's report model was first called that, and is `ModelStatusReport` now.

### 9. Only `omnibase-core` is installed

Installing `omnibase-core` on its own gives you the library and no `onex` command. Install `omninode-onex`.

### 10. Writing the older envelope shape

A handler named `execute` that takes an envelope is the older shape. It runs, and `onex validate` prints an advisory about the generic name. Take the typed request, return the typed response, and name the method `handle`. The [Handler Authoring Guide](handler-authoring-guide.md#common-mistakes) shows the before and after.

### 11. Installing the package by name before it is published

`uv pip install acme-status` and `onex plugins install acme-status` both ask the package index for that name. Your package is not there. Install the wheel file you built, as step 12 does.

---

## Where to go next

- [Delegation quickstart](onex-plugin-quickstart.md): try OmniNode with no code.
- [Handler Authoring Guide](handler-authoring-guide.md): the handler on its own, with a file-writing effect.
- [Build Your First Node](omnibase-core-first-node.md): a compute node from scratch.
- [Effect Boundary Guide](onex-effect-boundary.md): marking and testing the non-deterministic parts of an effect.
- [Building on the ONEX runtime](getting-started-local.md): what the local runtime does, and how to read its results.
