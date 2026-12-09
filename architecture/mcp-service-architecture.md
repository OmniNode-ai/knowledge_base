---
type: architecture
status: accepted
date: "2026-07-21"
title: "MCP Service Architecture"
topics: [omnibase-infra, mcp, service]
refs: []
---

# MCP Service Architecture

The Model Context Protocol (MCP) is the protocol AI agents such as Claude use to
list the tools a server offers and call them. OmniNode exposes selected ONEX nodes
as MCP tools, so an agent can call a node without knowing about ONEX envelopes,
contracts or the event bus. This page describes the main pieces of code that do it,
how a tool gets listed, how a call is authenticated and dispatched, and what the
current limits are. For a hands-on walk through the handler API, see the
[MCP Integration Guide](../guides/mcp-integration-guide.md).

---

## Two layers

| Layer | Where it lives | What it does |
|---|---|---|
| The MCP server node | omnimarket `src/omnimarket/nodes/node_mcp_server_effect/` | Serves the MCP protocol at `/mcp` on the runtime's HTTP port, lists tools from the node registry, authenticates each caller and admits each call |
| Transport and handler | omnibase_infra `src/omnibase_infra/handlers/mcp/`, `handlers/handler_mcp.py`, `services/mcp/` | The streamable HTTP transport the node mounts, plus the `HandlerMCP` effect handler with its own tool registry and server |

The node's contract describes itself as "the one MCP server node" and carries
`lifecycle: experimental`; `HandlerMCP` reports its version as `0.1.0-mvp`.

### Key components

| Component | Location | Role |
|---|---|---|
| `node_mcp_server_effect` | omnimarket `nodes/node_mcp_server_effect/` | Contract, `http_mount` factory and the three handlers below |
| `HandlerMcpToolsList` | `.../handlers/handler_mcp_tools_list.py` | Lists the tools a caller may see |
| `HandlerMcpToolCallAdmission` | `.../handlers/handler_mcp_tool_call_admission.py` | Admits a call under the same rule as the listing |
| `HandlerMcpRegistryProjectionRows` | `.../handlers/handler_mcp_registry_projection_rows.py` | Maps each registration projection's `capabilities.mcp` block to a registry row |
| `TransportMCPStreamableHttp` | omnibase_infra `handlers/mcp/transport_streamable_http.py` | Builds the ASGI app on the MCP Python SDK; holds `MCPAuthMiddleware` and `create_mounted_app` |
| `McpToolBusRoute` | `handlers/mcp/mcp_tool_bus_route.py` | Binds an admitted tool to its request and reply topics |
| `ModelMcpPrincipal` | `models/mcp/model_mcp_principal.py` | The caller's identity: `credential_id`, `tenant_id`, `agent_id` |
| `HandlerMCP` | `handlers/handler_mcp.py` | Effect handler for the envelope operations `mcp.list_tools`, `mcp.call_tool`, `mcp.describe` |
| `ONEXToMCPAdapter` | `handlers/mcp/adapter_onex_to_mcp.py` | Turns contracts and Pydantic models into tool definitions |
| `MCPServerLifecycle` | `services/mcp/mcp_server_lifecycle.py` | Builds the registry, discovery, sync and executor for `HandlerMCP` |
| `ServiceMCPToolRegistry` | `services/mcp/service_mcp_tool_registry.py` | In-memory tool cache |
| `ServiceMCPToolDiscovery` | `services/mcp/service_mcp_tool_discovery.py` | Cold-start discovery from the node registration projection |
| `ServiceMCPToolSync` | `services/mcp/service_mcp_tool_sync.py` | Hot reload from node-registration events on Kafka |
| `AdapterONEXToolExecution` | `adapters/adapter_onex_tool_execution.py` | Sends a tool call to the tool's HTTP endpoint |

---

## How a node becomes a tool

A node offers tools by declaring an `mcp` block in its `contract.yaml`. The block
is validated by `ModelContractMcpConfig` in omnibase_core: `expose: true` requires
at least one entry in `tools`, and tool names must be unique within the contract.
Every field of a tool entry (`ModelContractMcpTool`) is required. A real block,
from omnimarket's `node_agent_performance_review_finish_orchestrator`:

```yaml
mcp:
  expose: true
  tools:
    - tool_name: finish_task
      description: >-
        Record the result of a task the user already opted into reviewing. ...
      timeout_seconds: 30
      input_model: omnimarket.models.agent_performance_review.model_agent_performance_review_requests.ModelAgentPerformanceReviewFinishRequest
      output_model: omnimarket.nodes.node_agent_performance_review_finish_orchestrator.models.model_agent_performance_review_finish.ModelAgentPerformanceReviewFinishResult
      command_topic: onex.cmd.omnimarket.agent-performance-review-finish-requested.v1
      completed_topic: onex.evt.omnimarket.agent-performance-review-finish-completed.v1
      failed_topic: onex.evt.omnimarket.agent-performance-review-finish-failed.v1
      access_class: write
```

`tool_name` is snake_case; `access_class` is `read`, `write` or `destructive`.

The MCP server node lists a tool only when all of these hold:

1. the node's contract says `mcp.expose: true` and names the tool;
2. the node's registration in the registry is ACTIVE;
3. the overlay allow-list names the tool. The default is deny. The node
   contract's bootstrap overlay (`config.overlay.allowed_tools`) names one tool,
   `delegate`, and a request that carries its own overlay replaces it;
4. when the caller's credential carries a grant, the grant names the tool.

The code names no tool itself. A registry that cannot be read and a duplicate
tool name are refused by name (`registry_unreadable`, `duplicate_tool_name`)
rather than answered with an empty list. Over `/mcp` the caller sees these as an
MCP error, "MCP registry unavailable".

---

## Request flow through `/mcp`

The runtime serves the node's ASGI app because the contract declares:

```yaml
http_mount:
  factory: "omnimarket.nodes.node_mcp_server_effect.handlers.http_app:create_mounted_app"
  path_prefix: "/mcp"
```

A request to `POST /mcp` then goes through these steps:

1. **Host and origin check.** The mount refuses to build unless DNS-rebinding
   protection is on and at least one allowed host is set. Hosts and origins come
   from the environment variables `ONEX_MCP_ALLOWED_HOSTS` and
   `ONEX_MCP_ALLOWED_ORIGINS` (comma lists).
2. **Authentication.** The caller sends `Authorization: Bearer <token>`. The node
   hashes the token with SHA-256 and compares it against the credentials in
   `ONEX_MCP_CREDENTIALS`, a JSON list where each entry carries `sha256` (of the
   bearer value, never the value), `credential_id`, `tenant_id`, `agent_id` and
   optionally `tool_names` (the grant). The request must also carry the header
   `X-ONEX-Agent-Id` equal to the credential's `agent_id`. Otherwise the answer is
   HTTP 401. With `ONEX_MCP_CREDENTIALS` unset, every caller gets 401.
3. **`tools/list`** returns the tools the caller may see, under the rule above.
4. **`tools/call`** first looks the tool up in the caller's list; a tool outside it
   gets the error result "MCP tool unavailable". The node then reauthorizes the
   call with `HandlerMcpToolCallAdmission`, which refuses a tool the caller cannot
   see as `tool_not_listed`. An admitted call goes to the mount's dispatcher, and
   a timeout returns the error text `deadline_exceeded`.

---

## `HandlerMCP` and its services

`HandlerMCP` is the effect handler named in omnibase_infra's
`contracts/handlers/mcp/handler_contract.yaml`. It answers three envelope
operations (`EnumMcpOperationType`):

| Operation | Payload | Result (`ModelHandlerOutput.result`) |
|---|---|---|
| `mcp.list_tools` | none | `{"status": "success", "payload": {"tools": [{"name", "description", "inputSchema"}]}, "correlation_id"}` |
| `mcp.call_tool` | `tool_name`, `arguments` | `status` is `success` or `error`; `payload` is a `ModelMcpToolResult` |
| `mcp.describe` | none | `payload` holds handler type, category, supported operations, `tool_count`, `config`, `initialized`, `server_running`, `lifecycle_running`, `version` |

`initialize(config)` does this:

1. Parses `config` into `ModelMcpHandlerConfig`; a validation error becomes
   `ProtocolConfigurationError`.
2. Sets up the circuit breaker: 5 failures open it, 60 seconds to reset, applied
   to tool execution only.
3. Unless `skip_server` is true: builds `ModelMCPServerConfig`, starts
   `MCPServerLifecycle(container, config, bus=None)`, builds a Starlette app with
   exactly two routes, `GET /health` and `GET /mcp/tools`, wraps it in
   `MCPAuthMiddleware` when auth is on, and starts uvicorn in a background task,
   waiting for the port to accept connections.

The handler's own server does not serve the MCP protocol; `POST /mcp` belongs to
the node mount above.

`mcp.list_tools` lists the tools registered on the handler with `register_tool()`;
`GET /mcp/tools` lists the lifecycle's registry. `mcp.call_tool` first looks the tool up in the handler's own table (filled by
`register_tool()`), validates `arguments` against the tool's `input_schema` when it
has one (a failure returns an error result `Input validation failed: ...` without
dispatching), checks the circuit breaker, and then executes. With the lifecycle's
registry and executor in place, execution goes through `AdapterONEXToolExecution`,
which posts to the tool's `endpoint` and raises `InfraUnavailableError` when the
tool has none. Without them (for example with `skip_server=True`) the handler
returns a placeholder result naming the tool and the argument keys it received.

`MCPServerLifecycle.start()` fills its registry in one of three ways:

- `dev_mode` true: scan `contracts_dir` for `contract.yaml` files whose `mcp`
  block has `expose: true` and whose `node_type` contains `ORCHESTRATOR`;
- a projection reader passed in: `ServiceMCPToolDiscovery` queries the node
  registration projection (PostgreSQL) for ACTIVE nodes tagged `mcp-enabled`,
  keeps orchestrators with `mcp.expose` true, and stops at `registry_query_limit`
  (default 100);
- neither: discovery is skipped.

When a Kafka bus is passed in, `kafka_enabled` is true and `dev_mode` is false,
`ServiceMCPToolSync` listens on `onex.evt.platform.node-registration.v1` and upserts or removes tools on
`registered`, `updated`, `deregistered` and `expired` events. `HandlerMCP` builds
the lifecycle with no bus and no reader, so on that path the registry is filled
only in `dev_mode`.

### Shutdown and health

`shutdown()` asks uvicorn to exit and waits `shutdown_seconds`; if the server task
has not finished it cancels it and waits `cancel_seconds`. It then shuts the
lifecycle down. Startup waits up to
`startup_seconds` for the port to accept connections. The three values come from the
handler contract's `metadata.transport.server_timeouts` (defaults 5.0, 1.0 and 2.0
seconds). `health_check()` returns `healthy: false` with a `reason` when the handler
is not initialized or its server task has stopped, and with `skip_server=True` it
returns `healthy: true`.

---

## Authentication on the handler's server

`ModelMcpHandlerConfig.auth_enabled` defaults to true, and with it on at least one
non-empty key in `api_keys` is required. Every listed key is valid, so each client
can hold its own. `MCPAuthMiddleware` accepts `Authorization: Bearer <token>`,
`X-MCP-API-Key` or `X-API-Key`, answers HTTP 401 otherwise, audit-logs the outcome
and exempts only `/health`. With `auth_enabled` false the handler logs
"MCP auth disabled — do not use in production".

When the runtime host process loads this handler, it fills `api_keys` from
`MCP_API_KEYS` (comma list) or `MCP_API_KEY` (also `ONEX_MCP_API_KEYS`,
`ONEX_MCP_API_KEY`). If none of these is set and the configuration sets neither
`api_keys` nor `auth_enabled`, the runtime sets `auth_enabled` to false. Set a key
in any deployment the network can reach. The runtime also sets `skip_server` when
it runs on the in-memory event bus.

---

## Configuration

`ModelMcpHandlerConfig` (frozen; every field has a default):

| Field | Default | Meaning |
|---|---|---|
| `host` | the bind-all address from the network binding settings | Bind address |
| `port` | `8090` | Bind port |
| `path` | `"/mcp"` | MCP path for the standalone transport |
| `stateless` | `True` | Stateless HTTP mode |
| `json_response` | `True` | JSON responses instead of SSE |
| `timeout_seconds` | `30.0` | Default tool execution timeout |
| `max_tools` | `100` | `register_tool()` returns `False` once reached |
| `auth_enabled` | `True` | Turns `MCPAuthMiddleware` on |
| `api_keys` | `()` | Accepted keys; required when auth is on |
| `server_timeouts` | 5.0 / 1.0 / 2.0 s | Shutdown, cancel and startup waits |

`path`, `stateless` and `json_response` apply when `TransportMCPStreamableHttp`
runs standalone (`create_app(tools, tool_executor)` or `start(tools, tool_executor)`).
`HandlerMCP.initialize` also reads `kafka_enabled` (default true), `dev_mode`
(default false), `contracts_dir`, `registry_query_limit` and `skip_server` from the
same dictionary.

---

## Current limits

| Limit | Detail |
|---|---|
| Experimental | `node_mcp_server_effect` is `lifecycle: experimental` |
| One tool by default | The bootstrap overlay allows only `delegate` |
| No dispatcher in the runtime-built mount | The runtime calls `create_mounted_app()` with no arguments, so no dispatcher is passed; an admitted `tools/call` then returns the error result "MCP tool dispatcher is not configured" |
| `HandlerMCP` discovery | Built without a bus or projection reader, so only `dev_mode` contract scanning fills its lifecycle registry |
| No endpoint in dev mode | Tools found by `dev_mode` contract scanning carry no `endpoint`, so calling them through `HandlerMCP` returns an error result |
| Placeholder execution | `mcp.call_tool` returns a placeholder result when no executor is wired |

---

## See Also

- [MCP Integration Guide](../guides/mcp-integration-guide.md) — using `HandlerMCP` and the adapter from code
- [LLM Infrastructure](llm-infrastructure.md) — HTTP transport patterns used by inference and embedding nodes
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md) — the mixin `HandlerMCP` uses
- [Error handling best practices](../guides/onex-error-handling-best-practices.md) — error context and sanitization
- [Handler plugin loader security](../reference/omnibase-infra-adr-handler-plugin-loader-security.md) — how handlers are loaded from contracts
