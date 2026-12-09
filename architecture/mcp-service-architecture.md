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
contracts or the event bus. For a hands-on walk through the handler API, see the
[MCP Integration Guide](../guides/mcp-integration-guide.md).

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

## How an agent reaches a tool

The MCP server node (omnimarket `node_mcp_server_effect`) serves the MCP protocol at `/mcp` on the runtime's HTTP port,
lists tools from the node registry, authenticates each caller and admits each call.
The runtime serves the node's ASGI app because the node's contract declares:

```yaml
http_mount:
  factory: "omnimarket.nodes.node_mcp_server_effect.handlers.http_app:create_mounted_app"
  path_prefix: "/mcp"
```

The MCP server node lists a tool only when all of these hold:

1. the node's contract says `mcp.expose: true` and names the tool;
2. the node's registration in the registry is ACTIVE;
3. the overlay allow-list names the tool. The default is deny;
4. when the caller's credential carries a grant, the grant names the tool.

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

## `HandlerMCP`

`HandlerMCP` is the effect handler named in omnibase_infra's
`contracts/handlers/mcp/handler_contract.yaml`. It answers three envelope
operations (`EnumMcpOperationType`): `mcp.list_tools`, `mcp.call_tool` and
`mcp.describe`.

1. `initialize(config)` parses `config` into `ModelMcpHandlerConfig`; a validation
   error becomes `ProtocolConfigurationError`.
2. Unless `skip_server` is true, `initialize` also starts `MCPServerLifecycle` and a
   uvicorn server with two routes, `GET /health` and `GET /mcp/tools`, wrapped in
   `MCPAuthMiddleware` when auth is on. The handler's own server does not serve
   the MCP protocol; `POST /mcp` belongs to the node mount above.
3. `mcp.list_tools` lists the tools registered on the handler with
   `register_tool()`; `GET /mcp/tools` lists the lifecycle's registry.
4. `mcp.call_tool` first looks the tool up in the handler's own table (filled by
   `register_tool()`), validates `arguments` against the tool's `input_schema` when
   it has one (a failure returns an error result `Input validation failed: ...`
   without dispatching), checks the circuit breaker, and then executes. With the
   lifecycle's registry and executor in place, execution goes through
   `AdapterONEXToolExecution`, which posts to the tool's `endpoint` and raises
   `InfraUnavailableError` when the tool has none. Without them (for example with
   `skip_server=True`) the handler returns a placeholder result naming the tool and
   the argument keys it received.

`ModelMcpHandlerConfig.auth_enabled` defaults to true, and with it on at least one
non-empty key in `api_keys` is required. `MCPAuthMiddleware` accepts
`Authorization: Bearer <token>`, `X-MCP-API-Key` or `X-API-Key`, answers HTTP 401
otherwise, audit-logs the outcome and exempts only `/health`.

When the runtime host process loads this handler, it fills `api_keys` from
`MCP_API_KEYS` (comma list) or `MCP_API_KEY` (also `ONEX_MCP_API_KEYS`,
`ONEX_MCP_API_KEY`). If none of these is set and the configuration sets neither
`api_keys` nor `auth_enabled`, the runtime sets `auth_enabled` to false. Set a key
in any deployment the network can reach.

## Where it lives

- The MCP server node: omnimarket `src/omnimarket/nodes/node_mcp_server_effect/`,
  which holds the node's contract, its `http_mount` factory and its handlers.
- The transport and `HandlerMCP`: omnibase_infra `src/omnibase_infra/handlers/mcp/`,
  `handlers/handler_mcp.py` and `services/mcp/`.

## Current limits

- In omnimarket, `node_mcp_server_effect` is marked `lifecycle: experimental`.
- In omnimarket, the MCP server node's bootstrap overlay allows only `delegate`.
- For the omnimarket MCP server node, the runtime calls `create_mounted_app()` with
  no arguments, so no dispatcher is passed and an admitted `tools/call` returns the error result
  "MCP tool dispatcher is not configured".
- In omnibase_infra, `HandlerMCP` builds its lifecycle without a bus or projection
  reader, so only `dev_mode` contract scanning fills its registry, and tools found
  that way carry no `endpoint`, so calling one through `HandlerMCP` returns an
  error result.

---

## See Also

- [MCP Integration Guide](../guides/mcp-integration-guide.md) — using `HandlerMCP` and the adapter from code
- [LLM Infrastructure](llm-infrastructure.md) — HTTP transport patterns used by inference and embedding nodes
- [Circuit breaker implementation](../guides/omnibase-infra-circuit-breaker-implementation.md) — how the circuit breaker mixin works
- [Error handling best practices](../guides/onex-error-handling-best-practices.md) — error context and sanitization
- [Handler plugin loader security](../reference/omnibase-infra-adr-handler-plugin-loader-security.md) — how handlers are loaded from contracts
