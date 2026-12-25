---
type: reference
status: current
date: "2026-08-25"
title: "CI Documentation Validation Setup"
topics: [ci, markdown-link-check, cross-repo-standard]
refs: []
---

# CI Documentation Validation Setup

How to add markdown link validation to an ONEX repository.

**Origin**: migrated from omnibase_core, where the original document is no longer present.
The link validator is the module `omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check`;
run it with `uv run python -m omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check --verbose`. The package may also publish an
`onex-validate-links` script, but callers should not rely on it.

## Pre-commit Hook (repos with omnibase_core dependency)

Add to `.pre-commit-config.yaml` in a `- repo: local` block:

```yaml
- id: onex-validate-links
  name: Validate markdown links
  entry: uv run python -m omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check --verbose
  language: system
  types: [markdown]
  pass_filenames: false
  stages: [pre-commit]
```

Repos with this hook active: omnibase_core, omniclaude, omnimemory. omnibase_spi has it
commented out; omnibase_infra and omniintelligence do not use the hook and run the
reusable workflow below instead.

## CI via Reusable Workflow (all repos)

```yaml
jobs:
  docs:
    uses: OmniNode-ai/omnibase_core/.github/workflows/validate-docs.yml@main
    with:
      check-external: true
```

For repos **without** omnibase_core as a dependency:

```yaml
jobs:
  docs:
    uses: OmniNode-ai/omnibase_core/.github/workflows/validate-docs.yml@main
    with:
      check-external: true
      standalone: true
```

`standalone: true` runs the validator from a temporary environment holding omnibase_core
(`uv run --no-project --with omnibase_core python -m omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check`) instead of
expecting it in the project's own dependencies.

## Configuration File

Create `.markdown-link-check.json` in the repository root:

```json
{
    "ignorePatterns": [
        {"pattern": "^https://linear\\.app"},
        {"pattern": "^https://github\\.com/OmniNode-ai"},
        {"pattern": "^http://localhost"},
        {"pattern": "^https://localhost"}
    ],
    "excludeFiles": [
        ".pytest_cache/**",
        ".venv/**",
        "venv/**",
        "node_modules/**",
        "archived/**"
    ],
    "checkExternal": false,
    "externalTimeout": 5000
}
```

- `ignorePatterns`: regex patterns for URLs to skip (`{"pattern": "regex"}` per entry).
- `excludeFiles`: glob patterns for files to skip entirely.
- `checkExternal`: whether to check HTTP/HTTPS links (overridden by `--check-external`).
- `externalTimeout`: timeout in milliseconds for external link checks.

## Cross-Repo Validation

To validate links that reference other repos (e.g. `omnibase_spi/docs/REGISTRY.md`):

```bash
uv run python -m omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check --verbose --cross-repo-root /path/to/workspace
```

## CLI Reference

```bash
V=omnibase_core.nodes.node_markdown_links_check_compute.runtime_markdown_links_check
uv run python -m $V                              # Validate all internal links
uv run python -m $V --verbose                    # Show all checked links
uv run python -m $V --check-external             # Also check HTTP/HTTPS links
uv run python -m $V docs/                        # Validate specific directory
uv run python -m $V --config path/to/config.json # Custom config file
uv run python -m $V --cross-repo-root /path      # Cross-repo link resolution
```

Exit codes: `0` = all valid, `1` = broken links, `2` = script error.

## Versioning

The reusable workflow's header says callers use `@main`, and that if its interface changes
incompatibly a tagged release (e.g. `@v1`) will be created for callers to pin to. In practice
the callers in the OmniNode repositories pin the workflow to a specific commit or tag.
