---
type: guide
status: current
date: "2026-12-07"
title: "Connect your first service to OmniNode"
topics: [extension, effect, node, adapter, protocol, packaging, onex]
refs:
  - guides/run-a-status-check-before-delegating.md
  - guides/handler-authoring-guide.md
  - guides/getting-started-local.md
  - guides/omnibase-core-first-node.md
  - guides/onex-effect-boundary.md
  - guides/onex-plugin-quickstart.md
summary: "For a developer who asks how to connect their service to OmniNode. Follow one request from the onex command to a local status service and back, build the extension file by file with tests at each step, then build the wheel, install it in a fresh environment and run the check from outside the source directory, the way a teammate would. The follow-on guide runs a status check before delegating a task."
---

# Connect your first service to OmniNode

Say your team has a status API. You want someone to be able to ask OmniNode "Is billing up?" without knowing the API's URL or its response format. You'll build a Python package that adds one command to `onex`, OmniNode's command-line tool: `onex node status_check`. It takes a service name and returns a status. A node is one named unit of work that `onex` can run. The example includes a local HTTP server, so you won't need a cloud account, a model or a real status API.

**Try it first.** You need Python 3.12, [uv](https://docs.astral.sh/uv/) and port 8765 free. Clone this repository and run the finished example's check:

<!-- walk: skip -->
```bash
git clone https://github.com/OmniNode-ai/knowledge_base.git
cd knowledge_base
./guides/examples/acme-status/check-wheel-install.sh
```

It builds a wheel (an installable Python package), installs it in a fresh environment and asks about `billing` from outside the source tree. The first run downloads about 180 packages and can take a minute or more. The output is long: a package list, the run's log, and the run's result file as JSON, with the answer under `handler_result`. One log line is labelled `ERROR` and mentions `DEGRADED BUS`. That is expected, and step 11 explains it. The last line is the one to check. It starts with `billing check passed`. If port 8765 is in use, the script stops and says so. The [finished example](examples/acme-status/README.md) holds the code for this guide and the next one, so you can read it instead of typing it.

**Build your own.** Start below in an empty directory. The walkthrough targets `omninode-onex==0.0.3` on Python 3.12; [the example](examples/acme-status/) includes the files behind each step. Once your wheel works, [use the check before delegating a task](run-a-status-check-before-delegating.md). If you only want OmniNode to hand tasks to a model, which OmniNode calls delegation, and you don't need code of your own, start with the [no-code quickstart](onex-plugin-quickstart.md).

---

## 1. One request, there and back

You ask OmniNode about `billing`. Your code asks the status service, checks the reply and hands back an answer.

```text
there:  onex node status_check  ->  your code  ->  GET /status/billing  ->  the status service
back:   healthy: true           <-  your code  <-  {"service": "billing", "state": "up"}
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

Your extension is four pieces, each with one job.

- The **contract** (`contract.yaml`) is the node's description: its name, its typed input and output, the handler that answers, and the setting it needs. `onex` reads it to find your code.
- The **handler** answers one request. It takes the typed input, asks for a status and returns the typed output. It never knows whether the status came from a real service.
- The **protocol** is the handler's written-down need: "a place that tells me a service's status". It names no vendor.
- The **adapter** is the code that fills that need for one status service. It sends the question, checks the reply and turns every failure into one of the protocol's errors.

An exit code tells you whether the check worked. The `healthy` field tells you whether the service is up.

| What happened | What it is | What you get |
|---|---|---|
| "billing is up" | The status service answered about `billing`. | Exit 0, `healthy: true`. |
| "checkout is down" | The status service answered about `checkout`. | Exit 0, `healthy: false`. A `degraded` report also gives `false`. |
| "I couldn't check checkout" | A failed check. There was no usable answer: the status service could not be reached, did not know the service, or answered about a different one. | The handler raises an error, and the run ends with exit code 1. |

Step 11 lets you try all three: ask about `billing`, ask about `checkout`, then stop the status service and ask again.

In tests you can give the handler an in-memory adapter. The command-line run always uses the HTTP adapter. Changing `ACME_STATUS_URL` changes the address that adapter calls, not which adapter is used. Step 6 comes back to this.

A word on the kinds of node, because you will see them named. A **compute** node transforms data in memory and does no input or output. A **reducer** folds a stream of events into state. An **orchestrator** decides which other nodes run. An **effect** node touches the outside world: a file, a database, an HTTP call. Connecting to a new service is, almost always, an effect node, and that is what you build here. `onex new node NAME --type effect|compute|reducer|orchestrator` scaffolds any of the four.

---

## 2. Set up

Use Python 3.12, [`uv`](https://docs.astral.sh/uv/) and Bash or Zsh. Start in an empty directory.

```bash
mkdir acme && cd acme
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install omninode-onex==0.0.3 pytest==9.2.0
onex init acme-status
cd acme-status
onex new node status-check --type effect
mkdir -p src/acme_status/{models,protocols,adapters}
touch src/acme_status/{models,protocols,adapters}/__init__.py
```

Install `omninode-onex`, not `omnibase-core` alone. Only `omninode-onex` gives you the `onex` command. The version is pinned because a newer one may change what the steps below rely on. Unpinned, you get whatever is newest on the day you read this. The install downloads about 180 packages the first time. Every command from here on runs inside `acme-status` with the environment active. To start over, delete the `acme` directory and run the block again.

`onex new node` writes a working node that returns an empty answer. The steps below replace its files one at a time and add a few of your own. Leave `node_status_check_effect.py` alone. This extension does not use it.

The `touch` command gives each new directory an `__init__.py`, marking it as a Python package.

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

    An implementation does not need to check that the report is about the service
    asked for. The handler does, for every implementation.
    """

    def get_status(self, service: str) -> ModelStatusReport:
        """Return the current status of ``service``."""
        ...
```

Four decisions are in those lines. Settle them before you write an adapter.

1. **Name.** `ProtocolStatusSource`, named for the role and not for a vendor.
2. **Methods.** Only what the handler needs. Here, one.
3. **Input and output.** Every adapter takes a service name (a string) and returns a `ModelStatusReport`. The handler never has to interpret a vendor's raw response.
4. **Errors.** The protocol promises three codes: `NOT_FOUND` for an unknown service, `NETWORK_ERROR` for a connection problem, and `OPERATION_FAILED` for an unusable response. A report that says "down" is still a report.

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
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from pydantic import ValidationError

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["AdapterStatusSourceHttp"]


def _is_http_address(base_url: str) -> bool:
    """True for http://host[:port][/path] or the https form, with no query string or fragment."""
    try:
        address = urllib.parse.urlsplit(base_url)
        has_host = address.scheme in ("http", "https") and bool(address.hostname) and address.port != 0
    except ValueError:
        # An unclosed IPv6 bracket, or a port that is not a number in range.
        return False
    # The service path is added after the base, so a query string or fragment would swallow it.
    return has_host and "?" not in base_url and "#" not in base_url


class AdapterStatusSourceHttp:
    """GET <base_url>/status/<service>"""

    def __init__(self, base_url: str, timeout_seconds: float = 5.0) -> None:
        if not _is_http_address(base_url):
            # Caught here, a mistyped address is a setup error. Left alone, urllib raises a bare ValueError.
            # The address is not repeated in the error, because an address can carry a credential.
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.CONFIGURATION_ERROR,
                message="the status URL must look like http://host[:port][/path], with no query string or fragment",
            )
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
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.NETWORK_ERROR,
                message="the status source cannot be reached",
                service=service,
            ) from exc
        try:
            report = ModelStatusReport.model_validate(json.loads(body))
        except (ValueError, ValidationError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered with something unusable",
                service=service,
            ) from exc
        return report
```

Both adapters follow the same rules, and these rules are what make an adapter replaceable.

- **Translate every vendor failure into the protocol's errors.** No `HTTPError` and no `KeyError` leaves an adapter. Chain the original with `from exc`, so the cause is kept.
- **Return the typed model, never the vendor's raw reply.** A reply that does not fit the model is an `OPERATION_FAILED`, not a crash later.
- **The handler checks that the answer is about the question, for every adapter.** A reply can fit the model perfectly and still answer the wrong question: you ask about `checkout` and a faulty status service, or a mistaken entry in an in-memory table, gives a valid report that says `billing` is up. The handler (step 6) compares the report's `service` with the name it asked about and raises `OPERATION_FAILED` when they differ, so no adapter can pass a mislabeled report on and yours does not repeat the check. Without it, a caller reads "billing is up" as "checkout is up". Step 7 tests it against every adapter.
- **Pass context as keyword arguments.** `ModelOnexError` takes extra keywords (`service=service`) as its context. Do not wrap them in a `context=` dict, which would nest them one level down.
- **Keep secrets and addresses out of the code.** The adapter takes its address as an argument.
- **Refuse a bad address when the adapter is built.** An address such as `status.internal`, with no `http://` or `https://` in front, would otherwise surface on the first request as a bare `ValueError` from `urllib`, outside the protocol's errors. So would an unclosed bracket or a port that is not a number, and `http://:8765` names no host at all. A base address may end in a path, such as `https://status.example/api`, but not in a query string or fragment, because `/status/<service>` is added after it. The constructor raises `CONFIGURATION_ERROR` for each of these and says what form the address must take. It does not repeat the address, because an address can carry a credential.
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    try:
        server = make_server(port)
    except OSError as exc:
        raise SystemExit(f"status service: cannot listen on port {port}: {exc.strerror}") from exc
    print(f"status service listening on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("status service stopped")
```

Started from the command line, it prints `status service listening on http://127.0.0.1:8765`, and `status service stopped` when you press Ctrl-C. If the port is already taken, it exits with one line that says so.

### Step 6. The handler

The handler is where the work happens. It also enforces the one rule no adapter is trusted with: the report must be about the service that was asked for. It has one method, `handle`, which takes the typed input and returns the typed output. `onex` carries each request inside a wrapper called an event envelope. The runtime, the part of `onex` that runs your node, unwraps it before calling `handle` and wraps your answer again, so your handler never sees it. This replaces the scaffold's handler file.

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
        if status.service != request.service:
            # A well-formed answer can still answer the wrong question, whichever adapter gave it.
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered about a different service",
                service=request.service,
                answered_service=status.service,
            )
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

The handler tests cover the distinction from section 1: "down" is a valid answer, and an unreachable status service is a failed check. Every file they import exists by now, so you can run them as soon as you have saved the file: `python -m pytest tests -q` should end with `13 passed`. Step 9 runs the whole suite.

File: [`tests/test_status_check_handler.py`](examples/acme-status/tests/test_status_check_handler.py)

```python
import pytest
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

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


MALFORMED_ADDRESSES = [
    "status.internal",
    "http://:8765",
    "http://[::1",
    "http://status.internal:port",
    "http://status.internal/api?region=west",
    "http://status.internal/api#top",
]


@pytest.mark.parametrize("address", MALFORMED_ADDRESSES)
def test_a_malformed_address_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", address)
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert raised.value.error_code == EnumCoreErrorCode.CONFIGURATION_ERROR


def test_a_malformed_address_is_not_repeated_in_the_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", "http://user:made-up-token@:8765")
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert "made-up-token" not in str(raised.value)
    assert "made-up-token" not in str(raised.value.context)


def test_an_empty_service_name_is_rejected_by_the_model() -> None:
    with pytest.raises(ValueError):
        ModelStatusCheckInput(service="")
```

### Step 7. The tests every adapter must pass

One test file against the protocol, run through every adapter. A new adapter is accepted when it passes the same tests as the others. This file is the specification of the protocol, in code. The `http_source` fixture starts the local status service above on a free port. The `mislabeled_source` fixture runs the test once per adapter, each holding a valid report about `billing` where the answer about `checkout` belongs: the in-memory adapter has it stored under the key `checkout`, and the HTTP adapter talks to a faulty service that answers about `billing` whatever you ask. The `truncated_source` fixture is a service that sends the headers and part of the body and then closes the connection.

File: [`tests/conftest.py`](examples/acme-status/tests/conftest.py)

```python
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.local_status_service import make_server
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.protocols.protocol_status_source import ProtocolStatusSource


@pytest.fixture
def http_source() -> Iterator[AdapterStatusSourceHttp]:
    server = make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()


class _AlwaysBillingHandler(BaseHTTPRequestHandler):
    """A status service with a bug: whatever you ask about, it answers about billing."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"service": "billing", "state": "up", "detail": ""}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(params=["memory", "http"])
def mislabeled_source(request: pytest.FixtureRequest) -> Iterator[ProtocolStatusSource]:
    """Every adapter, holding a valid report about billing where checkout's report belongs."""
    if request.param == "memory":
        yield AdapterStatusSourceMemory({"checkout": ModelStatusReport(service="billing", state="up")})
        return
    server = HTTPServer(("127.0.0.1", 0), _AlwaysBillingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()


class _TruncatedBodyHandler(BaseHTTPRequestHandler):
    """A status service whose connection opens fine and closes before the body is complete."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "100")
        self.end_headers()
        self.wfile.write(b'{"service": "bill')
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def truncated_source() -> Iterator[AdapterStatusSourceHttp]:
    server = HTTPServer(("127.0.0.1", 0), _TruncatedBodyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()
```

File: [`tests/test_status_source_contract.py`](examples/acme-status/tests/test_status_source_contract.py)

```python
import pytest
from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.protocols.protocol_status_source import ProtocolStatusSource
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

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


def test_a_base_address_with_a_path_is_accepted() -> None:
    AdapterStatusSourceHttp("https://status.example/api/")


def test_unreachable_source_raises_network_error() -> None:
    dead = AdapterStatusSourceHttp("http://127.0.0.1:9", timeout_seconds=0.5)
    with pytest.raises(ModelOnexError) as raised:
        dead.get_status("billing")
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_an_interrupted_answer_raises_network_error(
    truncated_source: AdapterStatusSourceHttp,
) -> None:
    with pytest.raises(ModelOnexError) as raised:
        truncated_source.get_status("billing")
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_a_report_about_another_service_is_refused_by_the_handler(
    mislabeled_source: ProtocolStatusSource,
) -> None:
    handler = HandlerStatusCheck(source=mislabeled_source)
    with pytest.raises(ModelOnexError) as raised:
        handler.handle(ModelStatusCheckInput(service="checkout"))
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED
```

The last test asks about `checkout` but gets a well-formed report about `billing`. The handler must refuse it even if the adapter accepted the JSON. The interrupted-response test covers a different case: if the connection closes before the body is complete, the adapter must raise `NETWORK_ERROR`.

When you add a vendor, include it in both fixtures: `source` for a known and an unknown service, and `mislabeled_source` for a valid report about the wrong service. Otherwise the wrong-service test still exercises only the original adapters.

### Step 8. Compatibility: test the new output against the old consumer

Other nodes will read your output. Both output models here forbid unknown fields, so a consumer that holds the old model rejects an output with a new field in it. Add this test now, and keep it. When you change the output, you will edit it.

File: [`tests/test_output_compatibility.py`](examples/acme-status/tests/test_output_compatibility.py)

```python
from typing import Literal

import pytest
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from pydantic import BaseModel, ConfigDict, ValidationError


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

The last line should read `26 passed`, followed by a time. A smaller number means a test file is missing or misnamed. Above it pytest prints a `PytestDeprecationWarning` about `asyncio_default_fixture_loop_scope`. It comes from a test plugin that was installed with `omninode-onex`, not from your code. At this point the suite covers the adapters, the handler and compatibility with an older consumer.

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
- **Topics.** Nodes pass requests and results as messages on a bus, and a topic is a named channel on it. Commands come in on `subscribe_topics`. The result goes out on `publish_topics`. `terminal_event` is the topic the runtime treats as "done". Topic names follow `onex.cmd.<package>.<name>.v1` for commands and `onex.evt.<package>.<name>.v1` for events. On one machine, `onex node` keeps the bus in memory, so you do not have to run one.
- **The handler.** `handler` and `handler_routing.default_handler` both name your class. Keep them pointing at the same one.
- **The dependencies.** `required_env` lists the environment variables the node reads, with no hidden default. `handler_dependencies` lists the protocols the handler needs.

Give the contract a `name` and a `contract_version`. `onex validate` refuses a contract without `contract_version` (section 8 shows the error), and `onex plugins install` also refuses one without `name`. The [Handler Authoring Guide](handler-authoring-guide.md) explains the binding in more depth. The public `node_transcript_read_effect` node in [omnimarket](https://github.com/OmniNode-ai/omnimarket/tree/v0.4.340/src/omnimarket/nodes/node_transcript_read_effect) is a small, real effect node with the same shape.

`onex` finds your node through a Python entry point in `pyproject.toml`. This also fixes the package settings you will ship in step 12, so replace the whole file. The entry point names the node on the left and the package that holds `contract.yaml` on the right.

File: [`pyproject.toml`](examples/acme-status/stages/connect-pyproject.toml)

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

Install the project into the active environment in editable form (`-e`), which links the environment to your source directory so that your edits take effect without reinstalling. Then check the contract:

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
       Issues: 9
         - tests/conftest.py: Line 24: Class name '_AlwaysBillingHandler' contains anti-pattern 'Handler' - use specific domain terminology
         - tests/conftest.py: Line 24: Class name '_AlwaysBillingHandler' should use PascalCase
         - tests/conftest.py: Line 27: Function name 'do_GET' should use snake_case
         - tests/conftest.py: Line 50: Class name '_TruncatedBodyHandler' contains anti-pattern 'Handler' - use specific domain terminology
         - tests/conftest.py: Line 50: Class name '_TruncatedBodyHandler' should use PascalCase
         ... and 4 more
All validations passed!
```

The nine issues are advisories about the three stand-in servers: the status service in the example and the two faulty ones in the tests. Their class and method names come from Python's `http.server`. The list shows the first five. They do not fail the check. Entry points are read when you install, so if you edit them later, run the install again.

### Step 11. Run the whole trip

Start the local status service in one terminal, from `acme-status` with the environment active.

<!-- walk: background -->
```bash
python -m acme_status.local_status_service
```

It prints `status service listening on http://127.0.0.1:8765` and waits. If it prints `cannot listen on port 8765` instead, another program holds that port, and an answer from that program would not test your extension. Stop that program and start the service again. Or pass another port, `python -m acme_status.local_status_service 8777`, and use that port in every `ACME_STATUS_URL` in this step.

Open a second terminal in `acme/acme-status`. Activate the same environment there (activation in the first terminal doesn't carry over), then ask about `billing`:

<!-- walk: wait-port 8765 -->
```bash
source ../.venv/bin/activate
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input input.json
```

The log ends with `RuntimeLocal: result=completed`, and the exit code is 0. The run prints log lines but not the answer. It writes the answer to `.onex_state/workflow_result.json`, under `handler_result`. Print it:

```bash
python -c 'import json; print(json.dumps(json.load(open(".onex_state/workflow_result.json"))["handler_result"], indent=2))'
```

```json
{
  "service": "billing",
  "state": "up",
  "healthy": true,
  "detail": ""
}
```

That is the trip from section 1. In the log you will also see two lines that mention `RuntimeLocal DEGRADED BUS`, one of them labelled `ERROR`. That is expected here. They say no bus was declared, so the local runtime used an in-memory bus. Your node ran. The lines are about the transport.

Now ask about `checkout`, which the stand-in says is down, and print the answer the same way:

```bash
echo '{"service": "checkout"}' > down.json
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input down.json
python -c 'import json; print(json.dumps(json.load(open(".onex_state/workflow_result.json"))["handler_result"], indent=2))'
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

<!-- walk: before: kill %1 -->
<!-- walk: expect-exit 1 -->
```bash
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input input.json
```

The log ends with `RuntimeLocal: result=failed`, and the exit code is 1. The log lines go to standard error, and standard output holds only:

```json
{
  "error_type": "SkillRoutingError",
  "message": "Node 'status_check' run did not complete (result=failed).",
  "node_id": "status_check",
  "result": "failed"
}
```

The handler's own message, `the status source cannot be reached`, is not shown in 0.0.3, with or without `--verbose`. That is why step 6 tests the failure cases: a unit test shows the typed error. A clearer error from the run is **coming**.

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
uv pip install --python fresh-venv/bin/python acme-status/dist/acme_status-0.1.0-py3-none-any.whl omninode-onex==0.0.3
```

Run the billing check from an empty directory. The local status service ships in the wheel, so start it from the new environment:

```bash
mkdir -p elsewhere && cd elsewhere
../fresh-venv/bin/python -m acme_status.local_status_service &
status_pid=$!
sleep 1
```

Look for the `status service listening` line. If you see `cannot listen on port 8765` instead, something else holds the port, and its answer would not test your wheel. Stop that program and run the block again. Your shell also prints a line such as `[1] 12345` when a background job starts, and may print `Terminated` when you stop it. Both are normal.

<!-- walk: wait-port 8765 -->
```bash
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 ../fresh-venv/bin/onex node status_check --input input.json
kill "$status_pid"
wait "$status_pid" 2>/dev/null || true
```

The log ends with:

```text
RuntimeLocal: result=completed
```

While you're still in `elsewhere`, check the answer from the **installed wheel**. The result file is relative to the directory where you ran `onex`; the file in your source directory belongs to an earlier run.

```bash
../fresh-venv/bin/python - <<'PY'
import json

run = json.load(open(".onex_state/workflow_result.json"))
assert run["result"] == "completed", run["result"]
answer = run["handler_result"]
assert (answer["service"], answer["state"], answer["healthy"]) == ("billing", "up", True), answer
print(answer)
PY
cd ../acme-status
```

```text
{'service': 'billing', 'state': 'up', 'healthy': True, 'detail': ''}
```

An `AssertionError` instead means the wheel gave a different answer, or the run did not complete.

CI runs the same wheel check with [`check-wheel-install.sh`](examples/acme-status/check-wheel-install.sh) and the [tested versions](examples/acme-status/tested-versions.txt).

Your teammate now has what you built. There is no separate switch to turn one node on. A node is available when its package is installed and advertises the entry point, and it is gone when the package is uninstalled. To see what a package contributes, list its entry points:

```bash
python -c "from importlib.metadata import entry_points; print(sorted(e.name for e in entry_points(group='onex.nodes') if e.dist.name == 'acme-status'))"
```

```text
['status_check']
```

---

## 4. Connect your own service

If your API already serves `GET /status/<service>` and returns the example's JSON, point `ACME_STATUS_URL` at its base URL. If it uses a different route, credentials or different names for its states, change the HTTP adapter, not the handler. For example, if your API returns `{"component":"billing","available":false}`, the adapter can return `ModelStatusReport(service="billing", state="down")`. Read the name from the **response**; copying it from the request would hide a reply about the wrong service.

If your API needs a token, read it from an environment variable in the same place the handler reads `ACME_STATUS_URL`, pass it to the adapter as a constructor argument, and list the variable under `required_env` in `contract.yaml`.

Test the adapter against your API's real response shape. Change `local_status_service.py`, the stand-in that the `http_source` fixture starts, so that it answers the way your API does, and do the same for the two faulty stand-ins in `tests/conftest.py`. Keep the wrong-service test. Then run `python -m pytest tests -q`.

Before you hand the wheel to a teammate, check it against your test system. A passing check against the local stand-in doesn't prove your real endpoint or credentials work. This check needs no stand-in. First name your test system and a service it knows:

<!-- walk: skip -->
```bash
status_url="https://status.example.com"
service="billing"
```

Then run this from `acme-status`, with the environment active. It builds the wheel again, installs it in a new environment inside a new temporary directory, asks your API from there and prints the service name and state that came back. It deletes nothing and leaves you in `acme-status`:

<!-- walk: before: status_url=http://127.0.0.1:8767 service=checkout -->
<!-- walk: before: python -m acme_status.local_status_service 8767 & walk_own_pid=$! -->
<!-- walk: wait-port 8767 -->
<!-- walk: after: kill "$walk_own_pid" -->
```bash
uv build --wheel
own_dir="$(mktemp -d)"
uv venv --python 3.12 "$own_dir/venv"
uv pip install --python "$own_dir/venv/bin/python" dist/acme_status-0.1.0-py3-none-any.whl omninode-onex==0.0.3
mkdir "$own_dir/check"
"$own_dir/venv/bin/python" -c 'import json, sys; json.dump({"service": sys.argv[1]}, open(sys.argv[2], "w"))' "$service" "$own_dir/check/input.json"
(cd "$own_dir/check" && ACME_STATUS_URL="$status_url" "$own_dir/venv/bin/onex" node status_check --input input.json)
"$own_dir/venv/bin/python" - "$service" "$own_dir/check/.onex_state/workflow_result.json" <<'PY'
import json
import sys

service, result_file = sys.argv[1], sys.argv[2]
run = json.load(open(result_file))
assert run["result"] == "completed", run["result"]
answer = run["handler_result"]
assert answer["service"] == service, answer
print(answer["service"], answer["state"])
PY
```

The last line of output is the service you asked about and the state your API reported, for example `billing up`. `AssertionError: failed` means the check did not get a usable answer from your API. The run does not say why, so call the adapter from a test or a Python shell to see the typed error. If your adapter reads a token from another variable, set it on the same line as `ACME_STATUS_URL`. The environment and the run's files stay in `$own_dir`. Delete that directory when you no longer need them.

Your status check is not part of delegation yet. The next guide, [Run a status check before delegating a task](run-a-status-check-before-delegating.md), adds a second node that runs this check and hands a task to a model only if the service is healthy. You run it as its own command, `onex node gated_delegate`. It does not change `onex delegate`.

## 5. Sidebar: `onex plugins install` and signing

You do not need this to ship the extension above. It covers the `onex plugins` command, which is a different route from `uv pip install`.

`onex plugins install` runs `python -m pip install` for the name you give it, in your current environment, then validates the contract of every node the package advertises. On a failed validation it uninstalls the package again. It is meant for a package **name on the Python package index**. Do not give it a wheel file: pip installs the file, but the contract and signature checks are skipped. With `--dry-run` it skips the install and validates what is already installed:

```bash
onex plugins install --dry-run acme-status
```

```text
Validated: status_check v?

Dry run complete for acme-status
  Node: status_check
```

The `v?` is not a fault in your package. It reads a `version` key your contract does not have.

A real install, without `--dry-run`, needs `pip` in the environment. An environment made with `uv venv` has none, so there the command stops with `Error: pip install failed: ... No module named pip`. Where pip exists, a package like this one still ends with an error. Without `--allow-unsigned`, the command uninstalls the package again because it has no signature (see below). With `--allow-unsigned`, the package stays installed, but `onex plugins` expects it to declare an `onex.setup` capability, a setup hook that a plain node extension does not have, so the command reports that the package was installed and no plugin was enabled. The node then runs. Use `uv pip install` for a node extension, and keep `--dry-run`, which needs no pip, as a contract check.

A real install by name also refuses a package that has no `onex-signature` in its metadata, unless you pass `--allow-unsigned`. How to produce that signature is **coming**. Until then, an outside package installs through `onex plugins` only with `--allow-unsigned`, and the command warns that it is unsigned.

`onex plugins enable` and `disable` turn whole plugins on and off, the kind that declare `onex.setup`. They do not toggle individual nodes.

---

## 6. Version it

- **Version your package.** `version` follows semantic versioning. Removing or renaming a field, or changing a topic name, is a major release, because other nodes depend on those names.
- **Adding an output field is not automatically a minor change.** Output models here forbid unknown fields, so a consumer that still holds the old model rejects the new output. Before you call a change compatible, test the new producer's output against the old consumer. That is what `test_an_added_output_field_is_refused_by_the_old_consumer` in step 8 shows: the old consumer refuses a payload with one extra key. If your test fails, either release it as a major version, or let the consumers upgrade first.
- **Version your contract.** `contract_version` and `node_version` in `contract.yaml` are separate numbers, and they are structured, `{major, minor, patch}`, not strings. Raise `contract_version` when the shape of the input, the output or the topics changes.
- **Pin the range you tested.** The scaffold writes an unpinned `omnibase-core`. Replace it with the range you ran your tests against, as step 10 does. Here that is the 0.47 line. Tell people who install your wheel which `omninode-onex` to install it with, as this guide does with `==0.0.3`. A package that imports something undocumented from another package also declares that package as a dependency, at the version you tested. The next guide does that.
- **Ship the contract.** The wheel must contain `contract.yaml`, and it must sit in the package named by the entry point. Step 12 checks that by installing the wheel and running it, which is the check to trust.

---

## 7. What is not built yet

| What | State |
|---|---|
| Choosing an adapter from a deployment setting for your node | **Coming.** The contract field `handler_dependencies` exists, and a deployed runtime can bind each listed protocol to an implementation chosen by a deployment setting. The local `onex node` run does not bind them. It builds the handler with no arguments, and the handler builds its own adapter. On a runtime that does bind them, a listed protocol with no binding gets the contract refused, so the field only does its job once that binding exists. Locally it is documentation. |
| A documented route to put your protocol into the shared protocol package | **Coming.** The shared package, `omnibase-spi`, holds ready-made protocols, such as `ProtocolClock`, that you can reuse today. Declare it in your `dependencies` if you import from it. |
| Signing a package so `onex plugins install` accepts it without `--allow-unsigned` | **Coming.** |
| A per-node on and off switch, and an installed-extension listing with versions | **Coming.** |
| A shared place to publish an extension | **Coming.** |
| Delegation accepting your extension | **Not announced.** Today delegation has no place to plug your code in, so the next guide wraps it in a second node. Its section [What works today](run-a-status-check-before-delegating.md#what-works-today) lists the limits of doing that. |
| An error message from a failed handler on the `onex node` run | **Coming.** Today the run says only that it failed. See "The run fails and does not say why" below. |

---

## 8. Common mistakes

Each one is a real run. The text after "You see" is the part of the output that names the problem. The full output has more lines around it.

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

You sent, for example, `{"service": "billing", "extra": 1}`. You see:

```text
1 validation error for ModelStatusCheckInput
extra
  Extra inputs are not permitted [type=extra_forbidden, input_value=1, input_type=int]
```

Fix: send only the fields in the input model. Leave `extra="forbid"` on. It is what catches the typo.

### 4. The input breaks a rule of the model

You see:

```text
1 validation error for ModelStatusCheckInput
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

Running `onex validate .` on the same project ends with `[FAIL] contracts` and `Validation failures detected.` Fix: add `contract_version: {major: 1, minor: 0, patch: 0}`. Give the contract a `name` as well: `onex plugins install` refuses a contract without one.

### 6. The run fails and does not say why

A handler that raises, for example because `ACME_STATUS_URL` is not set, has no `http://` or `https://` in front, or names a status service that cannot be reached, ends the `onex node` run with exit code 1. You see the `SkillRoutingError` shown in step 11 and nothing about the cause. Fix: reproduce the call in a unit test or a Python shell, where the typed `ModelOnexError` is raised with its code and message. A clearer error from the run is **coming**.

### 7. The handler needs a constructor argument the runtime cannot give

The local runtime builds your handler with no arguments, apart from `state_root` and `event_bus`. A required argument of any other name means the handler cannot be built. Give every other argument a default, and build the real dependency inside the constructor, as the handler in step 6 does.

### 8. A class name trips the naming advisory

`onex validate` still ends with `All validations passed!`, and prints advisory lines under `[PASS] patterns`, as step 10 shows. A name such as `ModelServiceStatus` contains the anti-pattern `Service` and is advised to say what the thing is. Rename it. This guide's report model is called `ModelStatusReport` for that reason.

### 9. Only `omnibase-core` is installed

Installing `omnibase-core` on its own gives you the library and no `onex` command. Install `omninode-onex`.

### 10. Writing the older envelope shape

A handler named `execute` that takes an envelope is the older shape. It runs, and `onex validate` prints an advisory about the generic name. Take the typed request, return the typed response, and name the method `handle`. The [Handler Authoring Guide](handler-authoring-guide.md#common-mistakes) shows the before and after.

### 11. Installing the package by name before it is published

`uv pip install acme-status` and `onex plugins install acme-status` both ask the package index for that name, and your package is not there. In an environment made with `uv venv` the second stops even earlier, because it needs pip. Install the wheel file you built, as step 12 does.

---

## Where to go next

- [Run a status check before delegating a task](run-a-status-check-before-delegating.md): the next guide. Run your check before a delegated task starts.
- [Delegation quickstart](onex-plugin-quickstart.md): try OmniNode with no code.
- [Handler Authoring Guide](handler-authoring-guide.md): the handler on its own, with a file-writing effect.
- [Build Your First Node](omnibase-core-first-node.md): a compute node from scratch.
- [Effect Boundary Guide](onex-effect-boundary.md): marking and testing the non-deterministic parts of an effect.
- [Building on the ONEX runtime](getting-started-local.md): what the local runtime does, and how to read its results.
