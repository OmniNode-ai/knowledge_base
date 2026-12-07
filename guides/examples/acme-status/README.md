# acme-status

The complete example for the guide [Connect your first service to OmniNode](../../build-an-extension-effect-node.md). It is an OmniNode extension with one effect node, `status_check`. The node asks a status service how a named service is doing and returns one answer.

You don't need a cloud account, a model, or a real service to try it. The folder carries a tiny local status service.

Every code block in the guide is one of these files, linked from the guide in the order you create them. The guide's own checks keep the two the same.

## Run it

You need Python 3.12 and [`uv`](https://docs.astral.sh/uv/). From this folder:

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install omninode-onex pytest
python -m pytest tests -q
```

That is the command CI runs. To run the node itself:

```bash
uv pip install -e .
python -m acme_status.local_status_service &
echo '{"service": "billing"}' > input.json
ACME_STATUS_URL=http://127.0.0.1:8765 onex node status_check --input input.json
kill %1
```

The answer is in `.onex_state/workflow_result.json`, under `handler_result`. Try `checkout` as well. The local status service says it is down, which is a successful check with a negative answer.

## Install it the way a teammate would

`check-wheel-install.sh` builds the wheel, installs that wheel next to `omninode-onex` in a fresh environment, starts the local status service and runs the billing check from a directory that is not this one:

```bash
./check-wheel-install.sh
```

CI runs it too.

## Use it inside delegation

The second half of the guide, section 4, adds a second node, `gated_delegate`. It runs the status check and then, only if the service is healthy, the same delegation handler that `onex delegate` runs. A stand-in model, `local_model_service.py`, answers delegation's calls, so you need no model or key.

```bash
./check-delegate-composition.sh
```

The script builds the wheel, installs it next to `omninode-onex` in a fresh environment, uses a scratch home folder, and runs `onex delegate` alone and then the node three times: service up, service down, status service unreachable. CI runs it too.

## What is where

| File | What it is |
|---|---|
| `pyproject.toml` | The package, its entry point and its pinned range of `omnibase-core`. |
| `src/acme_status/models/model_status_report.py` | The report a status service gives. |
| `src/acme_status/protocols/protocol_status_source.py` | What the handler needs, with no vendor in it. |
| `src/acme_status/adapters/` | One adapter that holds answers in memory, for tests, and one that asks a status service over HTTP. |
| `src/acme_status/local_status_service.py` | The tiny status service to try it against. |
| `src/acme_status/nodes/status_check/` | The contract, the typed input and output, and the handler. `node_status_check_effect.py` is what `onex new node` wrote, and this example does not use it. |
| `src/acme_status/nodes/gated_delegate/` | The second node: the contract with its two steps, the typed input and output, and the handler that runs the check and then delegation. |
| `src/acme_status/adapters/adapter_delegation_onex.py` | The one file that calls the delegation handler. |
| `src/acme_status/local_model_service.py`, `stand-in-model-overrides.txt` | A stand-in model for delegation to talk to, and the settings that point delegation at it. |
| `tests/` | The adapter tests every adapter must pass, the handler tests, and the check of a new output field against the old consumer, the gated node's handler tests and the check of its contract's steps. |

In tests you supply the in-memory adapter. From the command line this example uses HTTP. Choosing a different adapter through deployment settings isn't supported by the local runner yet.
