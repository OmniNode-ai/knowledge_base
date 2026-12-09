---
type: guide
status: current
date: "2026-07-21"
title: "MCP Integration Guide"
topics: [omnibase-infra, mcp, integration]
refs: []
---

# MCP Integration Guide

This guide shows a developer how to make a node's operation visible as an MCP tool,
how to build tool definitions in code, and how to configure the `HandlerMCP` effect
handler. MCP is the protocol AI agents such as Claude use to list a server's tools
and call them.

For how the pieces fit together (the MCP server node in omnimarket, the transport
and handler in omnibase_infra, discovery, authentication and the current limits),
read [MCP Service Architecture](../architecture/mcp-service-architecture.md) first.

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
overlay allow-list names it.

---

## Step 2 — Build tool definitions in code

`ONEXToMCPAdapter` (`omnibase_infra.handlers.mcp.adapter_onex_to_mcp`) holds a cache
of `MCPToolDefinition` objects. To derive tool parameters from a Pydantic model,
use its two static helpers:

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

## Step 3 — Configure `HandlerMCP` for a test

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

For what `HandlerMCP` and the MCP server node do with a tool call, and their current
limits, read [MCP Service Architecture](../architecture/mcp-service-architecture.md).

---

## See Also

- [MCP Service Architecture](../architecture/mcp-service-architecture.md) — components, discovery, authentication and limits
- [Circuit breaker pattern](../architecture/onex-circuit-breaker-pattern.md) — the breaker `HandlerMCP` applies to tool execution
- `src/omnibase_infra/handlers/handler_mcp.py`, `handlers/mcp/`, `services/mcp/` in omnibase_infra
- `src/omnimarket/nodes/node_mcp_server_effect/` in omnimarket
