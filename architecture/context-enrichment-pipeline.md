---
type: architecture
status: accepted
date: "2026-06-24"
title: "Context Enrichment Pipeline Architecture"
topics: ["omniclaude", "context-injection", "hooks"]
refs: []
---

# Context Enrichment Pipeline Architecture

Context enrichment is a hook step, in the OmniNode Claude Code plugin, that would add short
project-specific notes to a prompt before the model sees it: a summary of long context, an analysis
of the current code changes, and similar past sessions, each produced by a model endpoint the user
configures. Its runner lives in the public `omniclaude` repository; the three enrichment
implementations live in `omnibase_infra`.

## Status: present in the repository, not run

Read this section before relying on anything below.

- **Nothing calls the runner in a standard install.** The runner,
  `plugins/onex/hooks/lib/context_enrichment_runner.py`, is called only from
  `plugins/onex/hooks/scripts/user-prompt-submit.sh`. The plugin's hook inventory lists that script
  as dormant: `hooks.json` does not register it, and no other script runs it. The registered prompt
  hook is `user_prompt_submit_bus_mirror.sh`, which records the prompt and adds no context (see
  [Hook Data Flow Architecture](hook-data-flow.md)).
- **Called by hand, the runner returns no enrichment.** It imports three handler classes from
  module paths that do not exist in the current `omnibase_infra` source
  (`omnibase_infra.nodes.node_llm_inference_effect.handlers.handler_summarization_enrichment` and
  its siblings). Each import is wrapped in `try/except ImportError` and leaves the class as `None`,
  so the runner finds no handler and prints its empty output.
- **The call shape does not match the implementations either.** The runner constructs each class
  with no arguments and calls `enrich(prompt=..., project_path=...)`; the `omnibase_infra` adapters
  take `enrich(prompt, context)`, and two of them require a `model` argument at construction.

[How OmniNode works](../guides/how-omninode-works.md) calls enrichment a separate, optional hook
pipeline; in a standard install of the full plugin it does not run.

## What the runner does

The runner is a script that reads one JSON object on stdin and always prints one JSON object and
exits 0.

1. **Gates.** If `ENABLE_LOCAL_INFERENCE_PIPELINE` or `ENABLE_LOCAL_ENRICHMENT` is not `true`
   (both default to `false`), it prints the empty output and exits. It then sets
   `OMNICLAUDE_EMIT_TIMEOUT` to `0.05` unless it is already set. If no handler class imported, it
   prints the empty output. `OMNICLAUDE_NO_HANDLERS=1` skips the imports entirely, for tests.
2. **Input.** It reads `prompt`, `session_id`, `correlation_id`, `project_path` and `agent_name`.
   Empty stdin, invalid JSON or an empty prompt produce the empty output.
3. **Run.** It starts one asyncio task per available handler, each with a 150 ms timeout, and waits
   for all of them under a 200 ms total timeout. Tasks still pending at 200 ms are cancelled; a task
   that raised or timed out counts as an empty result.
4. **Token cap.** It keeps successful, non-empty results. If their total exceeds 2,000 tokens
   (estimated as `int(len(text.split()) * 1.3) + 1`), it walks the results in the priority order
   summarization, code analysis, similarity and keeps each one that still fits under the cap. If
   none fits, it keeps the highest-priority result alone.
5. **Observability.** For every result, kept or dropped, `enrichment_observability_emitter.py`
   sends a `context.enrichment` event (topic `onex.evt.omniclaude.context-enrichment.v1`) through
   `emit_event()`, with fields such as `channel`, `model_name`, `outcome`, `latency_ms`,
   `tokens_before`, `tokens_after`, `similarity_score`, `fallback_used` and `was_dropped`. Errors
   here are logged and ignored. `emit_event()` needs a running emit daemon (see
   [Emit Daemon Architecture](emit-daemon-architecture.md)).
6. **Output.**

   ```json
   {"success": true, "enrichment_context": "<markdown>", "tokens_used": 450, "enrichment_count": 2}
   ```

   The empty output is the same object with `success: false`, an empty string and zeros.

`user-prompt-submit.sh` runs the runner through `run_with_timeout 1`, after routing, pattern
injection, advisories and intent classification, and, when it reports `success: true`, adds
`enrichment_context` to the `additionalContext` it builds.

## The enrichment adapters in omnibase_infra

The three implementations are in `src/omnibase_infra/adapters/llm/`. Each implements the SPI
protocol `ProtocolContextEnrichment` (`omnibase_spi`,
`src/omnibase_spi/protocols/intelligence/protocol_context_enrichment.py`):

```python
async def enrich(self, prompt: str, context: str) -> "ContractEnrichmentResult": ...
```

| Class (module) | What it does | Endpoint when no URL is passed |
|----------------|--------------|--------------------------------|
| `AdapterSummarizationEnrichment` (`adapter_summarization_enrichment.py`) | Returns `context` unchanged when it is under the token threshold (8,000 by default). Above it, asks a model for a summary of at most 2,048 tokens, and returns the raw context if the summary is not shorter. Constructor requires `model` and `transport_name`. | `LLM_QWEN_72B_URL` |
| `AdapterCodeAnalysisEnrichment` (`adapter_code_analysis_enrichment.py`) | Treats `context` as git diff text, or runs `git diff HEAD` when it is empty; truncates the diff at 32,000 characters and asks a coder model for structured notes. Constructor requires `model`. | `LLM_CODER_URL` |
| `AdapterSimilarityEnrichment` (`adapter_similarity_enrichment.py`) | Embeds the prompt, searches a Qdrant collection (`onex_sessions` by default, top 3) and returns the matches as markdown. Ignores `context`. | `LLM_EMBEDDING_URL` and `QDRANT_URL`, both required |

## Environment variables

| Variable | Read by | Meaning |
|----------|---------|---------|
| `ENABLE_LOCAL_INFERENCE_PIPELINE` | omniclaude runner | Outer gate, default `false` |
| `ENABLE_LOCAL_ENRICHMENT` | omniclaude runner | Inner gate, default `false` |
| `OMNICLAUDE_NO_HANDLERS` | omniclaude runner | `1` skips the handler imports |
| `OMNICLAUDE_EMIT_TIMEOUT` | omniclaude emit client | Set to `0.05` by the runner when unset |
| `LLM_QWEN_72B_URL` | omnibase_infra summarization adapter | Endpoint when `base_url` is not passed |
| `LLM_CODER_URL` | omnibase_infra code-analysis adapter | Endpoint when `base_url` is not passed |
| `LLM_EMBEDDING_URL`, `QDRANT_URL` | omnibase_infra similarity adapter | Required unless passed to the constructor |

## Key files

| File | Role |
|------|------|
| omniclaude `plugins/onex/hooks/lib/context_enrichment_runner.py` | The runner |
| omniclaude `plugins/onex/hooks/lib/enrichment_observability_emitter.py` | Per-result `context.enrichment` events |
| omniclaude `plugins/onex/hooks/scripts/user-prompt-submit.sh` | The only caller (unregistered) |
| omnibase_infra `src/omnibase_infra/adapters/llm/adapter_*_enrichment.py` | The three adapters |
| omnibase_spi `src/omnibase_spi/protocols/intelligence/protocol_context_enrichment.py` | The protocol |
