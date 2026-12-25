---
type: architecture
status: accepted
date: "2026-09-02"
title: "URL Contract Authority"
topics:
  - omnibase-core
  - url
  - contract
  - authority
refs: []
---

<!-- Migrated from omnibase_core:docs/architecture/URL_CONTRACT_AUTHORITY.md on 2026-09-02 -->

# URL Contract Authority

**Status**: Active
**Schema version**: v1.0.0

---

## Design goal

Every URL or endpoint address used by ONEX services must resolve from a
contract YAML file — never from a string literal embedded in Python source,
and never from a bare `os.environ[*_URL]` read. This makes the complete set
of external dependencies auditable from a single location, and lets operator
overlays remap any endpoint without touching committed code.

---

## Two authority surfaces

ONEX separates URL authority into two complementary surfaces:

| Surface | Authority file | Owner | Scope |
|---------|---------------|-------|-------|
| **Model / inference routing** | `src/omnimarket/configs/bifrost_delegation.yaml` (omnimarket) | Bifrost router | LLM backend URLs, inference provider endpoints, per-model routing tiers |
| **Non-model integration endpoints** | `src/omnibase_core/contracts/integrations/catalog.yaml` (this repo) | Core platform | GitHub API, Linear GraphQL, OpenRouter non-inference, projection API, bus bootstrap, dashboard data sources, operator-specific endpoints |

Keeping these surfaces separate avoids conflation between *routing policy*
(model selection, tier escalation) and *address authority* (where a service
lives). Both surfaces are exempt from the url-authority gate — URLs inside
authority files are canonical, not violations.

---

## Catalog structure

`contracts/integrations/catalog.yaml` groups entries in three categories:

| Category | Meaning |
|----------|---------|
| `external_apis` | Public SaaS endpoints (GitHub, Linear, OpenRouter). Always have a canonical public default; operators override for GHES / air-gap. |
| `internal_infra` | Self-hosted endpoints (projection API, Redpanda, the dashboard data source). No public default; `endpoint_url: null`. |
| `env_resolved` | Operator-only endpoints where no default exists and the operator always supplies the value (for example the secrets manager address and the deployment callback URL). |

Each entry declares:

```yaml
- id: github.rest_api            # stable dotted identifier
  description: >
    Short prose used by the resolver and in diagnostics.
  endpoint_url: "https://api.github.com"   # null if always operator-supplied
  endpoint_url_env: ONEX_GITHUB_API_URL    # optional; overrides endpoint_url
```

---

## Resolution contract

Python code must never read a `*_URL` env var directly or embed an `https://`
literal. Code should obtain endpoints from the integration catalog rather than
embedding URLs. The catalog resolver described here is planned and not yet in
the package; until it lands, the gate allows existing violations through a
baseline and requires `# url-authority-ok: <reason>` on any new exception.
The planned interface:

```python
from omnibase_core.contracts.integrations.catalog_resolver import (
    IntegrationCatalogResolver,
)

resolver = IntegrationCatalogResolver.load()
url = resolver.endpoint("github.rest_api")
```

The planned resolver would apply a site-specific overlay (env var
`ONEX_INTEGRATION_CATALOG_OVERLAY` or `~/.omninode/integration_overrides.yaml`)
at load time, so every deployment can remap endpoints without touching
committed YAML.

---

## Gate enforcement

`ValidatorUrlAuthority` enforces the "no URLs in source" rule as
a pre-commit hook (`check-url-authority`) and a required CI job
(`URL Authority Gate`). `omnibase_core`, `omnibase_infra`, `omnimarket`,
`omniclaude`, `omniintelligence` and `omnimemory` run the gate; it is not yet
wired in every repository. The gate reports five rule classes:

| Rule | Pattern |
|------|---------|
| `public-https-literal` | `"https://real.host.com/..."` in Python source |
| `env-url-read` | A process-environment read whose variable name ends in `_URL`, `_DSN` or `_ENDPOINT`: `os.environ[...]`, `os.environ.get(...)`, `os.getenv(...)`, from-os imports, or a key held in a constant |
| `url-const-assignment` | `BASE_URL = os.environ["FOO_URL"]` at module level |
| `localhost-literal` | A hardcoded `http(s)://` loopback connection-target literal |
| `msk-direct-broker-endpoint` | A direct managed-Kafka broker endpoint literal; also scanned in non-Python config and script files |

**Ratchet behavior**: existing violations at gate activation are baselined by
content fingerprint. Only NEW fingerprints fail the gate. The baseline may
only shrink (burn-down); `assert_baseline_shrinks_only` guards against gaming.

**Suppression**: `# url-authority-ok: <concrete reason>` on a specific line
suppresses that line for the first four rules; the `msk-direct-broker-endpoint`
rule cannot be suppressed. `# contract-config-ok:` exempts config-path env
reads.

---

## Adding a new integration

1. Add an entry to `catalog.yaml` under the correct category.
2. Set `endpoint_url` to the canonical value (or `null` if operator-only).
3. Add `endpoint_url_env` if operators can override it.
4. In calling code, take the endpoint from the catalog entry — zero literals.
5. Run `python -m omnibase_core.nodes.node_url_authority_check_compute.runtime_url_authority_check --all --repo <repo-name> --repo-root .` to
   confirm no new literal snuck into source.
6. Cite the catalog entry id in the PR body.

---

## Migration debt

Existing violations are tracked by repo in burn-down tickets. All repositories
share one baseline file in `omnibase_core`,
`src/omnibase_core/validation/baselines/url_authority_baseline.json`; each
repository's entries are tagged by repo name. The baseline may only shrink.

---

## Wiring (cross-repo pattern)

Each ONEX repo gets the `check-url-authority` pre-commit hook by pinning the
`omnibase_core` commit that includes the validator and adding the hook to the
repo's `.pre-commit-config.yaml`:

```yaml
- repo: https://github.com/OmniNode-ai/omnibase_core
  rev: <sha-of-omnibase_core-that-includes-validator>  # pragma: allowlist secret
  hooks:
    - id: check-stub-implementations
    - id: transport-mock-lint          # if the repo has that hook too
      args: [--baseline, config/validation/transport_mock_baseline.yaml]
    # url-authority ratchet.  Existing violations are frozen in the shared
    # baseline in omnibase_core.
    # New violations are blocked; burn-down tracked per-repo.
    - id: check-url-authority
      args:
        - --repo
        - <repo-name>
        - --repo-root
        - .
```

The CI gate (`.github/workflows/url-authority-gate.yml`) mirrors the
omnibase_core pattern:

```yaml
url-authority-gate:
  name: URL Authority Gate
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - name: Run url-authority gate (full-repo, against frozen baseline)
      run: |
        python -m omnibase_core.nodes.node_url_authority_check_compute.runtime_url_authority_check \
          --all \
          --repo <repo-name> \
          --repo-root .
```

---

## See also

- `src/omnibase_core/validation/validator_url_authority.py` — gate implementation
- `src/omnibase_core/validation/baselines/url_authority_baseline.json` — shared baseline
- `src/omnibase_core/contracts/integrations/catalog.yaml` — this authority catalog
- The shared baseline's per-repo entries track migration progress for each repository
