# CLAUDE.md

## If you are reading this repository to learn about OmniNode

Start with [llms.txt](llms.txt) or the one-page overview, [What OmniNode is, and where it stands](guides/what-is-omninode.md). In short: OmniNode hands coding-agent work to a model the user chooses, on their own machine or their own provider key; the model call never goes through OmniNode, every run leaves a receipt naming the model, and `onex metering` prices runs against a baseline model. OmniNode does not sell inference. The packages are public and MIT-licensed; the hosted service is not yet open to outside users. The [Delegation quickstart](guides/onex-plugin-quickstart.md) is the first path to try. Everything below this section is for contributors to this repository.

## Repository: OmniNode-ai/knowledge_base

Canonical home for OmniNode's external documentation, and the public architectural provenance system.

The charter is in [README.md](README.md); the rule deciding where any document belongs is in [docs-taxonomy.md](docs-taxonomy.md); the planned per-repository mapping is in [migration-manifest.yaml](migration-manifest.yaml). Read the taxonomy before adding a document — most "where does this go" questions are already answered there, and the answer is usually "here."

## Commands
- `uv run python scripts/validate.py` — run all eight checks: registered-location fail-closed sweep, frontmatter schema, filename naming convention, ADR `adr_id` uniqueness, `refs:` cross-references, sanitization, index freshness, and broken relative links
- `uv run python scripts/validate.py --export-schema [PATH]` — write the frontmatter JSON schema (default `schemas/frontmatter.schema.json`); CI fails if `schemas/frontmatter.schema.json` is out of date
- `uv run python scripts/validate.py --fix-indexes` — regenerate indexes (delegates to `generate_indexes.py`)
- `uv run python scripts/generate_indexes.py` — regenerate `indexes/{chronological,by-topic,by-type}.md` from frontmatter
- `uv run pytest tests/ -v` — run the validator's own test suite (required CI step)
- `uv run ruff check scripts/ tests/ guides/examples` — lint Python scripts (CI lints the same three paths)
- `uv run ruff format scripts/ tests/ guides/examples` — format Python scripts (CI runs this as `ruff format --check`)

## Gates
- `scripts/check_text_sanitization.py` — separate gate scanning commit messages (`--commit-msg-file`), PR title/body (`--pr-title`/`--pr-body`), and a commit range (`--commit-range`). Wired as a `commit-msg` pre-commit hook (`.pre-commit-config.yaml`) and the `sanitize-text` CI job (`.github/workflows/ci.yml`). It shares `scripts/sanitization_patterns.py` with `validate.py` and does NOT honor the `# sanitization-ok:` author allowlist.
- **Consequence for pull requests: a PR title, body, or commit message that names an internal ticket identifier fails CI.** This repository is public and deliberately carries no ticket references. Ticket-to-PR linkage is recorded in the internal tracker, not here. This is the gate working, not a gate to route around.
- The `validate` job in `.github/workflows/ci.yml` also runs the customer-guide primary-path check (`scripts/check_customer_guide_primary_path.py`), the schema-freshness diff and the drift-guard self-check; the `extension-example`, `extension-guide-walk` (`scripts/guide_walk.py`) and `extension-latest-versions` jobs and the separate `public-repo-hygiene` and `tutorials-pages` workflows run beside it.

## Rules
- Every markdown artifact file in `doctrine/`, `adrs/`, `architecture/`, `pivots/`, `experiments/`, `plans/`, `guides/`, `reference/`, `runbooks/` MUST have valid YAML frontmatter (validator skips `README.md` and `_template.md` for the frontmatter check only — those files are still sanitization-scanned). `deep-dives/` and `evidence/` were removed 2026-08-26 (self-hoster's-book scope ruling) and are no longer recognized sections — see `docs-taxonomy.md`.
- Discovery is recursive: a document nested in a subdirectory of any section is validated, not just top-level files
- No internal ticket references (in either case), internal IPs, internal host references, private repo URLs or names, secrets-manager references, email addresses, a person's name in an `owner`/`author` field (use a role such as `docs-maintainers`), profanity, text addressed to a coding agent (a plan banner telling an agent to execute the document), agent-memory file citations, or CI runner container names, a `<ticket>` redaction placeholder inside a title or heading (enforced by `sanitization_patterns.py`; set `ONEX_SANITIZATION_NAMES_FILE` to a file of names, one per line, kept outside the repository, and the gate also refuses any listed name; `tests/test_sanitization_content_classes.py` pins each class with positive and negative controls) — the sanitization guard covers every artifact file (including nested paths and section READMEs), the generated `indexes/`, `docs/` (brand notes and tutorial pages), `.github/` and `config/`, and the repository-root files listed in `ROOT_SANITIZED_FILES` (the charter documents, the migration manifest, `llms.txt` and the two root YAML config files)
- The private-repo-URL rule exempts an **explicit allowlist of exact public repository slugs** (`PUBLIC_REPO_SLUGS` in `scripts/sanitization_patterns.py`), anchored at a slug boundary — a `.git` clone suffix still passes, but a longer sibling name that merely *starts with* a public slug does not inherit the exemption and is blocked as a private repo URL. Making another org repository public means adding its exact slug to that tuple deliberately; `tests/test_sanitization_patterns.py` pins both directions, including the underscore candidate spellings, so a repository rename cannot silently change what this gate exempts.
- Cross-references in `refs:` must point to existing files
- Indexes must match generated output (run generate_indexes.py before committing)
- Every `.md`/`.yaml`/`.yml` file in the repository must live in a recognized location (an `ARTIFACT_DIRS` section, a generated-content dir, a `PLATFORM_SANITIZED_DIRS` directory, or the root-file allowlist in `scripts/validate.py`) or the registered-location check fails closed — a new top-level section or an unexpected root file is a build error, not a silent skip. Adding a genuinely new section means updating `ARTIFACT_DIRS`/`GENERATED_CONTENT_DIRS`/`PLATFORM_SANITIZED_DIRS`/`ROOT_SANITIZED_FILES` deliberately, and declaring a new top-level directory in `allowed_top_level` in `.public-repo-hygiene.yaml`.
- `validate.py` checks ADR `adr_id` uniqueness across `adrs/`. There is no exemption: any two files sharing an `adr_id` fail the build. (The former ADR-0010 collision was resolved by renumbering the later file to ADR-0052, which carries a former-id line.)
- Every artifact filename must match its section's naming convention (`validate.py` `_NAMING_PATTERNS`, documented in `CONTRIBUTING.md`): `adrs/ADR-NNNN-kebab-title.md` and `pivots/PIVOT-NNNN-kebab-title.md` carry a numbered decision-ledger id, never a date; `experiments/` and `plans/` carry a `YYYY-MM-DD-kebab-title.md` date prefix (point-in-time, frozen records); `doctrine/`, `architecture/`, `guides/`, `reference/`, and `runbooks/` carry no date in the filename at all (living reference docs revised in place — the date lives in frontmatter only, since `generate_indexes.py` reads frontmatter, never the filename). `README.md`/`_template.md` are exempt.

<!-- verified against scripts/, .pre-commit-config.yaml, and .github/workflows/ci.yml on 2026-12-09 -->
