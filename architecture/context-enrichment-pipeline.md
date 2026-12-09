---
type: architecture
status: accepted
date: "2026-06-24"
title: "Context Enrichment Pipeline Architecture"
topics: ["omniclaude", "context-injection", "hooks"]
refs: []
---

# Context Enrichment Pipeline Architecture

Context enrichment is a hook step, in the OmniNode Claude Code plugin, meant to add short
project-specific notes to a prompt before the model sees it: a summary of long context, an analysis
of the current code changes, and similar past sessions. Its runner lives in the public `omniclaude`
repository; the three enrichment implementations live in `omnibase_infra`.

[How OmniNode works](../guides/how-omninode-works.md) calls enrichment a separate, optional hook
pipeline; in a standard install of the full plugin it does not run (see "Current limits").

## How it works

1. **Caller.** The runner, `plugins/onex/hooks/lib/context_enrichment_runner.py`, is called from
   `plugins/onex/hooks/scripts/user-prompt-submit.sh`, which adds the runner's
   `enrichment_context` to the context it builds when the runner reports `success: true`.
2. **Gates.** The runner reads one JSON object on stdin and always prints one JSON object and exits
   0. If `ENABLE_LOCAL_INFERENCE_PIPELINE` or `ENABLE_LOCAL_ENRICHMENT` is not `true` (both default
   to `false`), it prints the empty output and exits.
3. **Run.** It starts one asyncio task per available handler, each with its own timeout, and a task
   that raised or timed out counts as an empty result.
4. **Output.**

   ```json
   {"success": true, "enrichment_context": "<markdown>", "tokens_used": 450, "enrichment_count": 2}
   ```

   The empty output is the same object with `success: false`, an empty string and zeros.

The three implementations are in `src/omnibase_infra/adapters/llm/` (summarization, code analysis
and similarity). Each implements the SPI protocol `ProtocolContextEnrichment` (`omnibase_spi`,
`src/omnibase_spi/protocols/intelligence/protocol_context_enrichment.py`):

```python
async def enrich(self, prompt: str, context: str) -> "ContractEnrichmentResult": ...
```

## Where it lives

- `omniclaude`: `plugins/onex/hooks/lib/context_enrichment_runner.py` (the runner).
- `omnibase_infra`: `src/omnibase_infra/adapters/llm/` (the three adapters).

## Current limits

- In `omniclaude`, the runner is called only from `user-prompt-submit.sh`, which `hooks.json` does
  not register and no other script runs, so nothing calls the runner in a standard install.
- In `omniclaude`, the runner constructs each handler class with no arguments and calls
  `enrich(prompt=..., project_path=...)`, while the `omnibase_infra` adapters take
  `enrich(prompt, context)` and two of them require a `model` argument at construction.
