---
type: guide
status: current
date: "2026-08-19"
title: "Adding an Agent"
topics: ["omniclaude", "agents", "how-to"]
refs: []
---

# Adding an Agent

## Overview

Agents are YAML files in `plugins/onex/agents/configs/`. They define a
named agent with activation patterns that the routing system uses to match
user prompts. Agent YAMLs are read by the agent router
(`plugins/onex/hooks/lib/agent_router.py`, `route_via_events_wrapper.py`) and
by the plugin's agent tooling. The `UserPromptSubmit` routing hook is not
registered in `hooks.json`, so a new agent is not injected into prompts
automatically; use it by dispatching the agent explicitly.

---

## Create the YAML File

Create `plugins/onex/agents/configs/my-agent.yaml`:

```yaml
schema_version: "1.0.0"
agent_type: "my_agent"

model: sonnet
disallowedTools: []
domain: my_domain
purpose: "What this agent is for, in at least 20 characters"

agent_identity:
  name: "agent-my-agent"
  description: "Brief description of what this agent does"
  color: "blue"

activation_patterns:
  explicit_triggers:
    - "keyword one"
    - "keyword two"
  context_triggers:
    - "phrase that implies this domain"
    - "another contextual phrase"
```

**Required fields** (the CI contract, `ModelAgentContract` in
`plugins/onex/hooks/lib/agent_contract_model.py`):

| Field | Description |
|-------|-------------|
| `agent_identity.name` | Kebab-case with `agent-` prefix, matching `^agent-[a-z][a-z0-9-]+$` (e.g., `agent-api-architect`) |
| `agent_identity.description` | Description shown in candidate list, at least 20 characters |
| `model` | `opus` or `sonnet` |
| `activation_patterns.explicit_triggers` | Exact keywords/phrases in user prompts; at least one trigger is required (the validator also reads `primary_triggers`, `automatic_triggers` and `triggers`), unless the agent sets `is_orchestrator: true` |
| `disallowedTools` | List of tools the agent must not use (may be `[]`) |
| `domain` | Domain classification (e.g., `api_design`) |
| `purpose` | Why the agent exists, at least 20 characters |

Nearly every shipped config also carries `schema_version: "1.0.0"`, `agent_type` (a
snake-case identifier such as `api_architect`, which the routing input model
requires) and `context_triggers`; the CI contract does not check them. Run
`bash plugins/onex/scripts/validate-all-agents.sh` to check your file against
the contract.

**Optional fields** (add as needed):

```yaml
agent_identity:
  color: "blue"          # Display color in UI (optional)

capabilities:
  primary:
    - "capability description one"
    - "capability description two"
  secondary:
    - "capability description three"

constraints:            # free-form; no shipped config uses it
  - "what this agent does NOT do"
```

---

## Define Activation Patterns

Good activation patterns are the difference between an agent that routes
correctly and one that never gets selected.

**Explicit triggers** match directly against the user's prompt text:

```yaml
explicit_triggers:
  - "openapi"
  - "rest api design"
  - "api schema"
```

**Context triggers** match on implied intent or domain language:

```yaml
context_triggers:
  - "designing HTTP endpoints"
  - "request response contract"
  - "path parameters"
```

Tips:

- Use lowercase strings. Matching is case-insensitive.
- Prefer specific phrases over single generic words.
- Avoid triggers that will collide with other agents (check existing configs
  in `plugins/onex/agents/configs/` before adding).
- Start with 3-5 explicit triggers and 2-3 context triggers. You can tune
  after testing.

---

## Test Routing

Verify the agent appears in the candidate list for expected prompts:

```bash
uv run python plugins/onex/hooks/lib/route_via_events_wrapper.py \
  "your test prompt here" \
  "test-correlation-id"
```

The output is a JSON object containing `selected_agent` (the router's pick),
`confidence`, and `candidates` (the top matches sorted by score, each with
`name`, `score`, `description` and `reason`), plus `reasoning`,
`routing_method`, `routing_policy`, `routing_path`, `latency_ms`, `domain`,
`purpose` and `event_attempted`. Your agent should appear in `candidates` for
prompts that match its triggers. Scores are ranking signals within one call, not
probabilities; see [Agent Routing Score Semantics](../reference/agent-routing-score-semantics.md).

```json
{
  "selected_agent": "agent-my-agent",
  "confidence": 0.92,
  "candidates": [
    {"name": "agent-my-agent", "score": 0.92, "description": "...", "reason": "Exact match: 'keyword one'"},
    {"name": "agent-debug", "score": 0.45, "description": "...", "reason": "..."}
  ],
  "reasoning": "...",
  "routing_method": "local",
  "routing_policy": "trigger_match"
}
```

The sample is abbreviated; the remaining keys are listed above.

If your agent does not appear, check:

1. Trigger phrases are present verbatim in the test prompt.
2. YAML syntax and required fields are valid
   (`bash plugins/onex/scripts/validate-all-agents.sh` lists every failure).
3. The file is in `plugins/onex/agents/configs/` (not a subdirectory).

---

## Verify in Candidate List

The routing system returns a ranked candidate list that Claude uses to select
the active agent. Confirm your agent:

- Scores higher than the next candidate for its domain prompts.
- Does not appear as top candidate for unrelated prompts (false positives
  reduce routing accuracy).

If scoring is off, adjust trigger specificity. More specific phrases score
higher than generic single words.

---

## Deploy

Deploy via the dev plugin marketplace. Agents live in the full plugin
`plugins/onex`, which loads only from the dev marketplace `omninode-tools-dev`;
the public `onex@omninode-tools` plugin ships only `/onex:delegate` and no agents.

```bash
claude plugin marketplace add plugins/onex-dev-marketplace   # first time only
claude plugin marketplace update omninode-tools-dev
claude plugin uninstall onex@omninode-tools-dev && claude plugin install onex@omninode-tools-dev
```

Start a new Claude Code session and dispatch your agent explicitly. To see how
a prompt routes, run the routing command from the Test Routing section.

---

## Reference

- Agent configs: `plugins/onex/agents/configs/*.yaml`
- Routing handler: `plugins/onex/hooks/lib/route_via_events_wrapper.py`
- Agent YAML contract: `plugins/onex/hooks/lib/agent_contract_model.py`
- Contract check: `plugins/onex/scripts/validate-all-agents.sh`
- Routing input model: `src/omniclaude/nodes/node_agent_routing_compute/models/model_agent_definition.py`
- Agent template: [AGENT.md Template](../reference/agent-md-template.md)
- Score semantics: [Agent Routing Score Semantics](../reference/agent-routing-score-semantics.md)
