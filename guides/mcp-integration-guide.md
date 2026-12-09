---
type: guide
status: current
date: "2026-07-21"
title: "MCP Integration Guide"
topics: [omnibase-infra, mcp, integration]
refs: []
---

# MCP Integration Guide

This guide shows a developer how to work with OmniNode's Model Context Protocol
(MCP) code: how to make a node's operation visible as an MCP tool, how to drive the
`HandlerMCP` effect handler from code and tests, and what to watch for. MCP is the
protocol AI agents such as Claude use to list a server's tools and call them.

For how the pieces fit together (the MCP server node in omnimarket, the transport
and handler in omnibase_infra, discovery, authentication and the current limits),
read [MCP Service Architecture](../architecture/mcp-service-architecture.md) first.
The MCP server node is marked experimental.

---

## Two ways a tool reaches an agent

| Path | Where | How a tool gets there |
|---|---|---|
| The MCP server node, served at `POST /mcp` by the runtime | omnimarket `node_mcp_server_effect` | Declared in the owning node's `contract.yaml` (`mcp:` block), ACTIVE in the registry, and allowed by the overlay |
| The `HandlerMCP` effect handler | omnibase_infra `handlers/handler_mcp.py` | Registered in code with `register_tool()`; in `dev_mode`, its lifecycle also scans a contracts directory |

Most of this guide is about the second path, because it is the one you call from
Python. Step 1 covers the first.

---

## Step 1 — Declare a tool in a node contract

A node offers tools through a top-level `mcp:` block in its `contract.yaml`,
validated by `ModelContractMcpConfig` (omnibase_core). `expose: true` needs at least
one entry under `tools`, tool names must be unique within the contract, and every
field of an entry is required:

| Field | Meaning |
|---|---|
| `tool_name` | snake_case name the agent sees |
| `description` | text shown to the agent |
| `timeout_seconds` | maximum seconds per call (positive integer) |
| `input_model`, `output_model` | dotted paths of the Pydantic request and result models |
| `command_topic` | topic the call is published on |
| `completed_topic`, `failed_topic` | reply topics; they must differ |
| `access_class` | `read`, `write` or `destructive` |

See the architecture page for a full block copied from a real contract. The MCP
server node then lists the tool when the node's registration is ACTIVE and the
overlay allow-list names it. The runtime builds the mount without an overlay, so
the allow-list is the bootstrap overlay in the MCP server node's contract, which
names only `delegate`; a new tool is not listed until that list names it.

---

## Step 2 — Build tool definitions in code

`ONEXToMCPAdapter` (`omnibase_infra.handlers.mcp.adapter_onex_to_mcp`) holds a cache
of `MCPToolDefinition` objects. It has two ways to fill it.

**From contracts.** `discover_tools(tags=None, contracts_root=None)` scans every
`contract.yaml` under `contracts_root` and adds one tool per entry of a valid
`mcp.expose: true` block. The input schema comes from the entry's `input_model`
(falling back to `{"type": "object"}` if it cannot be imported). Tools already in
the cache keep their place: manual registrations win on a name collision. With
`contracts_root=None` it only returns the cache, filtered by `tags`.

**By hand.** The signature is:

```python
async def register_node_as_tool(
    self,
    node_name: str,
    description: str,
    parameters: list[MCPToolParameter],
    *,
    version: str = "1.0.0",
    tags: list[str] | None = None,
    timeout_seconds: int = 30,
    input_schema: dict[str, object] | None = None,
) -> MCPToolDefinition:
```

To derive parameters from a Pydantic model, use the two static helpers:

```python
from omnibase_infra.handlers.mcp.adapter_onex_to_mcp import ONEXToMCPAdapter

schema = ONEXToMCPAdapter.pydantic_to_json_schema(MyRequestModel)
params = ONEXToMCPAdapter.extract_parameters_from_schema(schema)
```

`pydantic_to_json_schema` returns `{"type": "object"}` for a class that is not a
Pydantic model, unless you pass `raise_on_error=True`, which raises
`ProtocolConfigurationError`. `extract_parameters_from_schema` honours the schema's
`required` list and takes the first non-null type of a union.

---

## Step 3 — Drive `HandlerMCP` in a test

`HandlerMCP` takes the ONEX container in its constructor and its settings in
`initialize(config)`. With `skip_server=True` it starts no uvicorn server and binds
no port. This is the configuration omnibase_infra's own unit tests use
(`tests/unit/handlers/test_handler_mcp.py`):

```python
config = {
    "skip_server": True,
    "kafka_enabled": False,
    "dev_mode": True,
    "auth_enabled": False,
}
```

Authentication is on by default, and `ModelMcpHandlerConfig` refuses
`auth_enabled=True` with an empty `api_keys`, so a test either passes
`auth_enabled: False` or supplies a key: `"api_keys": ("test-key",)`.

A complete test flow:

```python
from unittest.mock import MagicMock
from uuid import uuid4

from omnibase_infra.handlers.handler_mcp import HandlerMCP
from omnibase_infra.handlers.mcp.adapter_onex_to_mcp import (
    MCPToolDefinition,
    ONEXToMCPAdapter,
)
from omnibase_infra.handlers.models.mcp import EnumMcpOperationType

handler = HandlerMCP(container=MagicMock())
await handler.initialize(config)

schema = ONEXToMCPAdapter.pydantic_to_json_schema(MyRequestModel)
tool = MCPToolDefinition(
    name="my_tool",
    tool_type="function",
    description="What the tool does.",
    version="1.0.0",
    parameters=ONEXToMCPAdapter.extract_parameters_from_schema(schema),
    input_schema=schema,
)
if not handler.register_tool(tool):   # synchronous; False once max_tools is reached
    raise RuntimeError("tool not registered")

listed = await handler.execute({
    "operation": EnumMcpOperationType.LIST_TOOLS.value,
    "payload": {},
    "correlation_id": str(uuid4()),
})
tools = listed.result["payload"]["tools"]   # each: name, description, inputSchema

called = await handler.execute({
    "operation": EnumMcpOperationType.CALL_TOOL.value,
    "payload": {"tool_name": "my_tool", "arguments": {"name": "value"}},
    "correlation_id": str(uuid4()),
})
print(called.result["status"])              # "success" or "error"
print(called.result["payload"]["content"])

await handler.shutdown()
```

What to expect:

- `inputSchema` in the list is built from the tool's `parameters`; argument
  validation on `mcp.call_tool` uses its `input_schema`. Set both, as above.
- Arguments that fail `input_schema` come back with `status: "error"` and a payload
  with `is_error: True` and `error_message` starting `Input validation failed:`;
  nothing is dispatched.
- A `tool_name` not registered on the handler raises `InfraUnavailableError`.
- With `skip_server=True` there is no lifecycle registry or executor, so a valid
  call returns a placeholder: `content` is
  `{"message": "Tool 'my_tool' executed successfully", "arguments_received": [...]}`.
- `mcp.describe` returns its data under `payload`: `tool_count`, `config`,
  `initialized`, `server_running`, `lifecycle_running` and others.
- `await handler.health_check()` returns
  `{"healthy": True, "skip_server": True, "transport_type": "mcp", "initialized": True}`.

---

## Step 4 — Run the handler with its server

With `skip_server` false, `initialize` starts uvicorn on `host:port` (default port
`8090`) with two routes, `GET /health` (no authentication) and `GET /mcp/tools`
(the lifecycle registry's tools). Every route except `/health` needs one of
`Authorization: Bearer <key>`, `X-MCP-API-Key: <key>` or `X-API-Key: <key>`, where
the key is one of `api_keys`:

```python
await handler.initialize({
    "port": 8090,
    "api_keys": ("client-a-key", "client-b-key"),
    "dev_mode": True,
    "contracts_dir": "/path/to/contracts",
})
```

In `dev_mode` the lifecycle registry is filled from orchestrator contracts under
`contracts_dir`.

When the runtime host process loads the handler, it reads the keys from
`MCP_API_KEYS` (comma list) or `MCP_API_KEY`. If neither the environment nor the
configuration supplies a key, and the configuration does not set `auth_enabled`,
the runtime turns authentication off. Set a key in any deployment the network can
reach.

On a running handler, `mcp.call_tool` looks the tool up in the handler's own table
and then in the lifecycle registry, so the tool must be in both.
`AdapterONEXToolExecution` then posts the call to the tool's `endpoint`. Tools found
by dev-mode contract scanning carry no endpoint, so a call to one returns an error
result saying the tool has no endpoint configured.

---

## Common mistakes

**Calling `register_tool` with keywords or `await`.** It is
`register_tool(self, tool: ProtocolMCPToolDefinition) -> bool`, synchronous, and
takes one tool object. Check its return value: `False` means `max_tools` (default
100) was reached and nothing was registered.

**Reading `output.result["tools"]`.** Every operation wraps its data:
`output.result["payload"]["tools"]`, `output.result["payload"]["tool_count"]`.

**Leaving authentication on with no key.** `initialize` raises
`ProtocolConfigurationError` ("auth_enabled=True but api_keys is empty"). Pass a
key, or `auth_enabled: False` for local tests only (when the handler starts its
server it then logs "MCP auth disabled — do not use in production").

**Using `mcp_enabled` in a contract.** The key is `mcp:` with `expose: true` and a
`tools` list. A contract with no `mcp:` block, or with `expose` absent or false, is
skipped silently; an `expose: true` block in any other shape fails
`ModelContractMcpConfig` and is skipped with a warning.

**Putting argument values in your own error messages.** Arguments can carry
secrets. Report tool names, operation names and correlation IDs only.

---

## See Also

- [MCP Service Architecture](../architecture/mcp-service-architecture.md) — components, discovery, authentication and limits
- [Circuit breaker pattern](../architecture/onex-circuit-breaker-pattern.md) — the breaker `HandlerMCP` applies to tool execution
- `src/omnibase_infra/handlers/handler_mcp.py`, `handlers/mcp/`, `services/mcp/` in omnibase_infra
- `src/omnimarket/nodes/node_mcp_server_effect/` in omnimarket
