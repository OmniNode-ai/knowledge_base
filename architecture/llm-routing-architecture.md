---
type: architecture
status: accepted
date: "2026-06-24"
title: "LLM Routing Architecture"
topics: ["omniclaude", "llm-routing"]
refs: []
---

# LLM Routing Architecture

This page covers one feature of the omniclaude Claude Code plugin: optional agent routing by a
local language model.

This page is not about delegation, which sends whole tasks to a model the user chose. Delegation
routing is described in [Delegation dispatch](delegation-dispatch.md) and
[Delegation routing contract](delegation-routing-contract.md). The wider agent routing pipeline is
in [Agent routing architecture](agent-routing-architecture.md), and the local model servers
themselves in [LLM infrastructure](llm-infrastructure.md).

All paths below are in the public `omniclaude` repository.

## How it works

`route_via_events()` in `plugins/onex/hooks/lib/route_via_events_wrapper.py` tries three paths in
order and returns the first result:

1. The ONEX routing nodes (the agent routing compute node and its emitter), whenever they can be
   loaded.
2. LLM routing, only when the ONEX node path returned nothing and LLM routing is enabled.
3. Trigger matching through `AgentRouter`. When nothing matches well, no agent is selected.

So LLM routing is a second path, not the first. A prompt routed by the ONEX nodes never reaches it.

When LLM routing runs, `_route_via_llm()` takes these steps and returns `None` on any failure,
which sends the prompt on to trigger matching:

1. Resolve the model endpoint from the routing contract (see below).
2. Health check: `GET <base url>/health`, which must return a 2xx status.
3. Build the agent definitions from the `AgentRouter` registry and a `ModelRoutingRequest`.
4. Call `HandlerRoutingLlm.compute_routing()`. The handler first honours an explicit request in the
   prompt (`@agent-name`, "use agent-X").

## Turning it on

`_use_llm_routing()` returns true only when all of these hold:

- `ENABLE_LOCAL_INFERENCE_PIPELINE` is truthy (the parent switch for local inference features).
- `USE_LLM_ROUTING` is truthy.
- The routing handler and the contract endpoint resolver can be imported.
- The `LatencyGuard` allows it (see below).

Truthy means one of `true`, `1`, `yes`, `on`, `y` or `t`. The repository's `.env.example` ships
both switches as `false`.

## Finding the model endpoint

omniclaude keeps no table of model endpoints. It reads the one routing contract, the
`bifrost_delegation.yaml` file shipped inside the installed `omnimarket` package
(`src/omnimarket/configs/bifrost_delegation.yaml` in that repository).
`HandlerContractEndpointResolver` (`src/omniclaude/handlers/handler_contract_endpoint_resolver.py`)
walks the contract's `backends` list in order and takes the first backend that has
`provider: local`, is not `explicit_pin_only`, and lists the wanted capability under
`capabilities`. The endpoint URL is the backend's literal `endpoint_url`, or else the value of the
environment variable named in `endpoint_url_env`, for example `BIFROST_LOCAL_CODER_ENDPOINT_URL`.
The value is the complete chat URL, such as `http://localhost:8000/v1/chat/completions`.

`_get_llm_routing_url()` asks the resolver for capabilities in this order: `classification`,
`documentation`, `reasoning`, `code_generation`. The wrapper strips `/v1/chat/completions` from the
resolved URL; a URL that does not end in that path is skipped.

## Timeouts and the latency guard

`LLM_ROUTING_TIMEOUT_S` sets the budget for the health check and for the routing call, each on its
own. The default is 0.1 seconds. A value at or below 0.01 or above 60 is rejected with a warning and
the default is used. Set a larger value when the model runs on another machine.

`LatencyGuard` (`plugins/onex/hooks/lib/latency_guard.py`) can switch LLM routing off. One of its
rules is latency: when the P95 of the last 100 routing calls exceeds 80 ms, once at least 10
samples exist, LLM routing is off until a 300-second cooldown has passed.

## Where it lives

- `plugins/onex/hooks/lib/route_via_events_wrapper.py`: the routing order, the switches, the
  endpoint lookup and the call.
- `src/omniclaude/nodes/node_agent_routing_compute/handler_routing_llm.py`: `HandlerRoutingLlm`, the
  model call and its fallback.

## Current limits

- omniclaude: there is no hardcoded fallback URL or model. A backend whose URL or model id is unset
  is skipped, and if no backend resolves, the prompt goes to trigger matching.
- omniclaude: because the health check and the routing call run one after the other, the worst
  case is about twice the timeout budget before the prompt falls through.
- omniclaude: `LatencyGuard` keeps all its state in memory, one guard per process.
