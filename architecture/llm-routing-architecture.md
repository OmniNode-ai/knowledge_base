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
local language model. When a user submits a prompt that is not a slash command, a plugin hook
picks the agent best suited to handle it. Normally the pick is made by trigger matching against the
agent registry. With LLM routing turned on, a local model can be asked to choose among the top
trigger candidates, and the
trigger match remains the fallback.

This page is not about delegation, which sends whole tasks to a model the user chose. Delegation
routing is described in [Delegation dispatch](delegation-dispatch.md) and
[Delegation routing contract](delegation-routing-contract.md). The wider agent routing pipeline is
in [Agent routing architecture](agent-routing-architecture.md), and the local model servers
themselves in [LLM infrastructure](llm-infrastructure.md).

All paths below are in the public `omniclaude` repository.

## Where LLM routing sits in the routing order

`route_via_events()` in `plugins/onex/hooks/lib/route_via_events_wrapper.py` tries three paths in
order and returns the first result:

1. The ONEX routing nodes (the agent routing compute node and its emitter), whenever they can be
   loaded.
2. LLM routing, only when the ONEX node path returned nothing and LLM routing is enabled.
3. Trigger matching through `AgentRouter`. When nothing matches well, no agent is selected.

So LLM routing is a second path, not the first. A prompt routed by the ONEX nodes never reaches it.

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
does the lookup:

- It walks the contract's `backends` list in order and takes the first backend that has
  `provider: local`, is not `explicit_pin_only`, and lists the wanted capability under
  `capabilities`.
- The endpoint URL is the backend's literal `endpoint_url`, or else the value of the environment
  variable named in `endpoint_url_env`, for example `BIFROST_LOCAL_CODER_ENDPOINT_URL` or
  `BIFROST_LOCAL_EMBEDDING_ENDPOINT_URL`. The value is the complete chat URL, such as
  `http://localhost:8000/v1/chat/completions`.
- The contract leaves the model id empty (`model_name: null`) for its local backends. The resolver
  then reads it from the variable paired with the endpoint variable: `LLM_CODER_MODEL_NAME` for the coder endpoint,
  `LLM_EMBEDDING_MODEL_NAME` for the embedding endpoint.
- A backend whose URL or model id is unset is skipped so the next one can serve. There is no
  hardcoded fallback URL or model; if nothing resolves, the result is `None`.

`_get_llm_routing_url()` asks the resolver for capabilities in this order: `classification`,
`documentation`, `reasoning`, `code_generation`. The routing handler appends the OpenAI chat path
itself, so the wrapper strips `/v1/chat/completions` from the resolved URL. A URL that does not end
in that path is skipped.

## One routing call

`_route_via_llm()` runs these steps and returns `None` on any failure, which sends the prompt on to
trigger matching:

1. Resolve the endpoint as above.
2. Health check: `GET <base url>/health`, which must return a 2xx status.
3. Build the agent definitions from the `AgentRouter` registry and a `ModelRoutingRequest`.
4. Call `HandlerRoutingLlm.compute_routing()`
   (`src/omniclaude/nodes/node_agent_routing_compute/handler_routing_llm.py`).

The handler first honours an explicit request in the prompt (`@agent-name`, "use agent-X"). Otherwise
it runs the trigger matcher and sends the model up to five scored candidates that meet the
confidence threshold (0.5), with `temperature` 0.0 and `max_tokens` 150. It checks that the name the
model returns is one of those candidates. If the model call fails or returns another name, the
handler falls back to the highest-confidence trigger candidate and records why; the wrapper marks
such a result `fallback_used`. If no trigger candidate meets the threshold, the handler does not
call the model at all and returns the agent `general-purpose` with confidence 0.0, also marked
`fallback_used`. The prompt template carries a version string (`_ROUTING_PROMPT_VERSION`) that is
reported with each decision.

### Timeouts

`LLM_ROUTING_TIMEOUT_S` sets the budget for the health check and for the routing call, each on its
own. The default is 0.1 seconds. A value at or below 0.01 or above 60 is rejected with a warning and
the default is used. The health check's HTTP timeout is 85% of the budget, so it fails cleanly
before the outer timeout fires. Because the two calls are sequential, the worst case is about twice
the budget before the prompt falls through. Set a larger value when the model runs on another
machine. The plugin's prompt hook runs the whole routing script under a five-second limit
(`plugins/onex/hooks/scripts/user-prompt-submit.sh`), so a budget near that limit cannot work.

## LatencyGuard

`LatencyGuard` (`plugins/onex/hooks/lib/latency_guard.py`) is an in-memory, one-per-process guard
with two independent ways to switch LLM routing off. The prompt hook starts the routing script as a
new process for each prompt it routes, so on that path the guard starts empty every time and its limits only
act within one run:

| Condition | Rule | Recovery |
|-----------|------|----------|
| Latency | P95 of the last 100 routing calls exceeds 80 ms, once at least 10 samples exist | Re-enabled after a 300-second cooldown |
| Agreement | The share of decisions where the model and trigger matching chose the same agent falls below 60% over a 3-day window, once at least 20 observations exist | Re-enabled when a new observation brings the rate back to 60% or more |

Latency is measured on the handler call (trigger matching plus the model call), not the health
check. Whenever the model path returns
a result, the wrapper runs trigger matching in the same call, compares the two picks and records the
outcome with `LatencyGuard.record_agreement()`.

## Events

Two LLM-specific events are emitted through the plugin's emit client, besides the general
`routing.decision` event. Both are fire-and-forget: a failed emit is
logged at debug level and routing continues. Topics are defined in `src/omniclaude/hooks/topics.py`
and `plugins/onex/lib/event_registry/omniclaude.yaml`.

**`llm.routing.decision`** goes to `onex.evt.omniclaude.llm-routing-decision.v1` when the result
is not marked `fallback_used`: the model picked a known agent, or the prompt named one explicitly. Because trigger matching runs first, the comparison fields hold real values.
The payload fields are `session_id`, `correlation_id`, `llm_agent`, `llm_confidence`,
`llm_latency_ms`, `used_fallback`, `model`, `fuzzy_agent`, `fuzzy_confidence`, `fuzzy_latency_ms`,
`agreement`, `routing_prompt_version` and `cost_usd` (always null today). It also repeats older
field names for existing consumers: `selected_agent`, `fuzzy_top_candidate`,
`llm_selected_candidate`, `model_used` and `fallback_used`.

**`llm.routing.fallback`** goes to `onex.evt.omniclaude.llm-routing-fallback.v1` in two cases:
the LLM path returned nothing, or the handler returned a result marked `fallback_used` (the model
call failed or named an unknown agent and the handler used its top trigger candidate, or no
candidate met the threshold). The payload is `session_id`, `correlation_id`, `fallback_reason`,
`llm_url` (currently always null) and `routing_prompt_version`.

## Failure behaviour

| Situation | Result |
|-----------|--------|
| A switch is off, or the routing handler or resolver cannot be imported | LLM routing is not attempted |
| `LatencyGuard` has tripped on latency or agreement | LLM routing is not attempted |
| No contract backend resolves for any of the four capabilities | `None`, fallback event, trigger matching |
| Health check fails or times out | `None`, fallback event, trigger matching |
| Routing call times out | Latency recorded with the guard, `None`, fallback event, trigger matching |
| Model call fails inside the handler, or the model names an unknown agent | Handler returns its best trigger candidate; fallback event |
| No trigger candidate meets the confidence threshold | Handler returns `general-purpose` without calling the model; fallback event |

## Key files

| File | Role |
|------|------|
| `plugins/onex/hooks/lib/route_via_events_wrapper.py` | Routing order, switches, endpoint lookup (`_get_llm_routing_url`), the call (`_route_via_llm`), event emission |
| `src/omniclaude/handlers/handler_contract_endpoint_resolver.py` | Reads local endpoints from the routing contract |
| `src/omniclaude/models/model_contract_endpoint.py` | `ModelContractEndpoint` and the base-URL stripping |
| `src/omniclaude/enums/enum_contract_capability.py` | Capability names a backend can declare |
| `src/omniclaude/nodes/node_agent_routing_compute/handler_routing_llm.py` | `HandlerRoutingLlm`, the model call and its fallback |
| `plugins/onex/hooks/lib/latency_guard.py` | Latency and agreement guard |
| `src/omniclaude/hooks/topics.py` | `LLM_ROUTING_DECISION` and `LLM_ROUTING_FALLBACK` topics |
