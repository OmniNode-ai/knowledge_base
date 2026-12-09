# Reference

Cross-repository factual lookup: node inventories, protocol catalogs, event surfaces, the repository registry, terminology, and shared standards. The distinguishing test is that the reader is trying to **look something up** — if they are trying to accomplish a task, it belongs in [`guides/`](../guides/README.md).

## What does not belong here

Versioned API reference generated from a release tag stays in its own repository. It is only true for the tag it was generated from, and separating it from the tooling that regenerates it guarantees it goes stale. This section is for conceptual and cross-repository reference: facts that span more than one repository, which no single repository can own without its copy immediately drifting from the others.

## This section is open

Frontmatter `type: reference`, with `status: draft | current | stale | deprecated`. The validator discovers files recursively, so a nested path is validated the same as a top-level one.

See [docs-taxonomy.md](../docs-taxonomy.md) for what belongs here, and [migration-manifest.yaml](../migration-manifest.yaml) for the planned mapping.

## Start here

The two pages most readers come for: what public evidence exists for delegation and the
platform, and which repositories make up the platform.

- [`public-proof-index.md`](public-proof-index.md) — Public proof index: delegation and the ONEX platform
- [`repository-registry.md`](repository-registry.md) — Repository Registry

## ONEX kernel reference (omnibase_core)

Conventions, the validation framework and its ownership map, node archetypes, and the
hand-maintained API surface pages, migrated out of the `omnibase_core` repository. The
"versioned API reference stays in its own repository" rule above is about reference that a
release tag regenerates; these pages have no generator and were maintained by hand, so leaving
them beside the code would not have kept them true to any tag.

- [`onex-capability-naming.md`](onex-capability-naming.md) — ONEX Capability Naming Conventions
- [`onex-docstring-templates.md`](onex-docstring-templates.md) — ONEX Contract Model Docstring Templates
- [`onex-error-code-standards.md`](onex-error-code-standards.md) — ONEX Error Code Standards
- [`onex-file-headers.md`](onex-file-headers.md) — File Header Conventions
- [`onex-naming-conventions.md`](onex-naming-conventions.md) — ONEX Naming Conventions
- [`onex-terminology-guide.md`](onex-terminology-guide.md) — Terminology Guide
- [`onex-version-semantics.md`](onex-version-semantics.md) — Version Field Semantics in ONEX Models
- [`omnibase-core-api-documentation.md`](omnibase-core-api-documentation.md) — ONEX Core Public API Reference
- [`omnibase-core-contract-validator-api.md`](omnibase-core-contract-validator-api.md) — Contract Validator API
- [`omnibase-core-manifest-models.md`](omnibase-core-manifest-models.md) — Manifest Models
- [`omnibase-core-mixin-discovery-api.md`](omnibase-core-mixin-discovery-api.md) — Mixin Discovery API
- [`omnibase-core-service-wrappers.md`](omnibase-core-service-wrappers.md) — ONEX Service Wrappers - Pre-Composed Production-Ready Node Classes
- [`omnibase-core-validation-framework.md`](omnibase-core-validation-framework.md) — Omnibase Core Validation Tools
- [`omnibase-core-validation-ownership.md`](omnibase-core-validation-ownership.md) — Validation Ownership
- [`omnibase-core-api-enums.md`](omnibase-core-api-enums.md) — Enums API Reference - omnibase_core
- [`omnibase-core-api-models.md`](omnibase-core-api-models.md) — Models API Reference - omnibase_core
- [`omnibase-core-api-nodes.md`](omnibase-core-api-nodes.md) — Nodes API Reference - omnibase_core
- [`omnibase-core-api-utils.md`](omnibase-core-api-utils.md) — Utils API Reference - omnibase_core
- [`omnibase-core-contracts.md`](omnibase-core-contracts.md) — Contract.yaml Reference
- [`onex-node-archetypes.md`](onex-node-archetypes.md) — Node Archetypes Reference
- [`omnibase-core-example-contracts.md`](omnibase-core-example-contracts.md) — Example Contracts
- [`omnibase-core-example-effect-contracts.md`](omnibase-core-example-effect-contracts.md) — NodeEffect Contract Examples

## ONEX terminology and topic naming

- [`onex-terminology.md`](onex-terminology.md) — ONEX Core Terminology
- [`onex-topic-taxonomy.md`](onex-topic-taxonomy.md) — ONEX Kafka Topic Naming Standard

## Cross-repository standards

Conventions that apply in more than one repository: event envelope field names, the
database boundary, typed metadata, documentation layout, test harness bindings and the
agent instruction file template.

- [`agent-md-template.md`](agent-md-template.md) — AGENT.md Template
- [`db-boundary-policy.md`](db-boundary-policy.md) — DB Boundary Policy
- [`dual-binding-cases.md`](dual-binding-cases.md) — Dual-Binding Test Cases — the Harness Convention
- [`event-envelope-field-names.md`](event-envelope-field-names.md) — Event Envelope Canonical Field Names
- [`standard-doc-layout.md`](standard-doc-layout.md) — Standard Documentation Layout
- [`typed-metadata-policy.md`](typed-metadata-policy.md) — Typed-Metadata Policy

## omnibase_infra

Pages migrated out of the `omnibase_infra` repository: conventions, topic taxonomy,
contract reference, migrations, and runtime ownership rules.

- [`omnibase-infra-contract-yaml-reference.md`](omnibase-infra-contract-yaml-reference.md) — Contract.yaml Reference
- [`omnibase-infra-dlq-quarantine-ownership.md`](omnibase-infra-dlq-quarantine-ownership.md) — DLQ Quarantine Ownership Semantics
- [`omnibase-infra-llm-endpoint-slo.md`](omnibase-infra-llm-endpoint-slo.md) — LLM Endpoint Service Level Objectives
- [`omnibase-infra-migration-versioning-convention.md`](omnibase-infra-migration-versioning-convention.md) — Migration Versioning Convention
- [`omnibase-infra-naming-conventions.md`](omnibase-infra-naming-conventions.md) — Naming Conventions
- [`omnibase-infra-node-registration-orchestrator.md`](omnibase-infra-node-registration-orchestrator.md) — Node Registration Orchestrator
- [`omnibase-infra-per-service-database-url-contract.md`](omnibase-infra-per-service-database-url-contract.md) — Per-Service Database URL Contract
- [`omnibase-infra-terminology-guide.md`](omnibase-infra-terminology-guide.md) — Terminology Guide
- [`omnibase-infra-topic-taxonomy.md`](omnibase-infra-topic-taxonomy.md) — ONEX Infrastructure Topic Taxonomy
- [`omnibase-infra-utility-directory-structure.md`](omnibase-infra-utility-directory-structure.md) — Utility Directory Structure
- [`omnibase-infra-validation-performance-notes.md`](omnibase-infra-validation-performance-notes.md) — Validation Performance Notes

### omnibase_infra decision records

Decision records written inside `omnibase_infra` and kept here as reference pages. Any
number in a title (ADR-001, ADR-010, ...) is that repository's own numbering, not an entry
in this knowledge base's decision ledger in [`adrs/`](../adrs/README.md).

- [`omnibase-infra-adr-any-type-pydantic-workaround.md`](omnibase-infra-adr-any-type-pydantic-workaround.md) — ADR: Use of Any Type as Pydantic 2.x JsonType Workaround
- [`omnibase-infra-adr-authoritative-environment-topology-owner.md`](omnibase-infra-adr-authoritative-environment-topology-owner.md) — ADR-010: OmniBase Infra Owns Authoritative Environment Topology
- [`omnibase-infra-adr-canonical-publish-interface-policy.md`](omnibase-infra-adr-canonical-publish-interface-policy.md) — ADR: Canonical Publish Interface Policy
- [`omnibase-infra-adr-consumer-group-naming.md`](omnibase-infra-adr-consumer-group-naming.md) — ADR: Kafka Consumer Group Naming Convention
- [`omnibase-infra-adr-cryptography-upgrade-46.md`](omnibase-infra-adr-cryptography-upgrade-46.md) — ADR: Cryptography Library Upgrade to v46.0.3
- [`omnibase-infra-adr-custom-bool-result-models.md`](omnibase-infra-adr-custom-bool-result-models.md) — ADR: Custom `__bool__` for Result Models
- [`omnibase-infra-adr-denormalize-capability-fields-in-registration-projections.md`](omnibase-infra-adr-denormalize-capability-fields-in-registration-projections.md) — ADR-005: Denormalize Capability Fields in Registration Projections
- [`omnibase-infra-adr-dsn-validation-strengthening.md`](omnibase-infra-adr-dsn-validation-strengthening.md) — ADR: Strengthen DSN Validation with urllib.parse
- [`omnibase-infra-adr-enum-message-category-node-output-separation.md`](omnibase-infra-adr-enum-message-category-node-output-separation.md) — ADR-002: Separation of EnumMessageCategory and EnumNodeOutputType
- [`omnibase-infra-adr-enum-message-category-vs-node-output-type.md`](omnibase-infra-adr-enum-message-category-vs-node-output-type.md) — ADR: EnumMessageCategory vs EnumNodeOutputType Distinction
- [`omnibase-infra-adr-error-context-factory-pattern.md`](omnibase-infra-adr-error-context-factory-pattern.md) — ADR: Error Context Factory Pattern with `with_correlation`
- [`omnibase-infra-adr-graceful-shutdown-drain-period.md`](omnibase-infra-adr-graceful-shutdown-drain-period.md) — ADR-001: Graceful Shutdown with Drain Period
- [`omnibase-infra-adr-handler-contract-schema-evolution.md`](omnibase-infra-adr-handler-contract-schema-evolution.md) — ADR: Handler Contract Schema Evolution Strategy
- [`omnibase-infra-adr-handler-plugin-loader-security.md`](omnibase-infra-adr-handler-plugin-loader-security.md) — ADR: Handler Plugin Loader Security Model
- [`omnibase-infra-adr-handler-type-vs-handler-category.md`](omnibase-infra-adr-handler-type-vs-handler-category.md) — ADR: EnumHandlerType vs EnumHandlerTypeCategory Distinction
- [`omnibase-infra-adr-kafka-required-infrastructure.md`](omnibase-infra-adr-kafka-required-infrastructure.md) — ADR: Kafka is Required Infrastructure (Rule #8)
- [`omnibase-infra-adr-llm-cost-tracking-spi.md`](omnibase-infra-adr-llm-cost-tracking-spi.md) — ADR-009: LLM Cost Tracking at the Infrastructure Layer
- [`omnibase-infra-adr-message-dispatch-engine-canonical-routing.md`](omnibase-infra-adr-message-dispatch-engine-canonical-routing.md) — ADR-006: MessageDispatchEngine as Canonical Consumer Routing Pattern
- [`omnibase-infra-adr-performance-baseline-thresholds.md`](omnibase-infra-adr-performance-baseline-thresholds.md) — ADR-004: Performance Baseline Thresholds for E2E Tests
- [`omnibase-infra-adr-projector-composite-key-upsert-workaround.md`](omnibase-infra-adr-projector-composite-key-upsert-workaround.md) — ADR: Projector Composite Key Upsert Workaround
- [`omnibase-infra-adr-protocol-design-guidelines.md`](omnibase-infra-adr-protocol-design-guidelines.md) — ADR: Protocol Design Guidelines
- [`omnibase-infra-adr-remove-handler-health-checks.md`](omnibase-infra-adr-remove-handler-health-checks.md) — ADR-003: Remove Health Check Methods from Handlers
- [`omnibase-infra-adr-soft-validation-env-parsing.md`](omnibase-infra-adr-soft-validation-env-parsing.md) — ADR: Soft Validation for Environment Variable Parsing
- [`omnibase-infra-adr-two-handler-systems.md`](omnibase-infra-adr-two-handler-systems.md) — ADR: Two Handler Systems in omnibase_infra

## omnibase_spi

- [`omnibase-spi-glossary.md`](omnibase-spi-glossary.md) — omnibase_spi Glossary
- [`omnibase-spi-protocol-design-standards.md`](omnibase-spi-protocol-design-standards.md) — omnibase_spi Protocol Design Standards
- [`omnibase-spi-validation-protocols.md`](omnibase-spi-validation-protocols.md) — omnibase_spi Validation Protocols

## omniclaude and Claude Code

- [`omniclaude-ci-cd-standards.md`](omniclaude-ci-cd-standards.md) — CI/CD Standards
- [`omniclaude-pr-validation-path.md`](omniclaude-pr-validation-path.md) — omniclaude PR Validation Path
- [`omniclaude-test-discipline.md`](omniclaude-test-discipline.md) — Test Discipline
- [`omniclaude-verification-doctrine.md`](omniclaude-verification-doctrine.md) — Verification Doctrine
- [`agent-routing-score-semantics.md`](agent-routing-score-semantics.md) — Agent Routing Score Semantics
- [`claude-code-posttooluse-output-shape.md`](claude-code-posttooluse-output-shape.md) — Claude Code PostToolUse updatedToolOutput Shape

## omnidash

- [`omnidash-component-manifest.md`](omnidash-component-manifest.md) — OmniDash ComponentManifest Schema
- [`omnidash-dashboard-definition.md`](omnidash-dashboard-definition.md) — OmniDash DashboardDefinition Schema
- [`omnidash-implementation-status.md`](omnidash-implementation-status.md) — OmniDash Implementation Status
- [`omnidash-typography-primitives.md`](omnidash-typography-primitives.md) — OmniDash Typography Primitives — Text and Heading

## omniintelligence

- [`omniintelligence-event-surface.md`](omniintelligence-event-surface.md) — OmniIntelligence Event Surface
- [`omniintelligence-node-inventory.md`](omniintelligence-node-inventory.md) — OmniIntelligence Node Inventory

## omnimarket

- [`omnimarket-node-build-loop-orchestrator.md`](omnimarket-node-build-loop-orchestrator.md) — OmniMarket node_build_loop_orchestrator
- [`omnimarket-node-catalog.md`](omnimarket-node-catalog.md) — OmniMarket Node Catalog
- [`omnimarket-node-golden-chain-sweep.md`](omnimarket-node-golden-chain-sweep.md) — OmniMarket node_golden_chain_sweep
- [`omnimarket-node-metadata.md`](omnimarket-node-metadata.md) — OmniMarket Node Metadata Reference
- [`omnimarket-node-service-registry-ownership.md`](omnimarket-node-service-registry-ownership.md) — OmniMarket node_service_registry Ownership
- [`omnimarket-node-ticket-pipeline.md`](omnimarket-node-ticket-pipeline.md) — OmniMarket node_ticket_pipeline

## omnimemory

- [`omnimemory-environment-variables.md`](omnimemory-environment-variables.md) — OmniMemory Environment Variables
- [`omnimemory-handler-reuse-matrix.md`](omnimemory-handler-reuse-matrix.md) — OmniMemory Handler Reuse Matrix
- [`omnimemory-memory-data-ownership.md`](omnimemory-memory-data-ownership.md) — OmniMemory Data Ownership
- [`omnimemory-runtime-plugins.md`](omnimemory-runtime-plugins.md) — OmniMemory Runtime Plugin System

## omniui

- [`omniui-onex-models-schema-mirror.md`](omniui-onex-models-schema-mirror.md) — OmniUI ONEX models schema mirror and its provenance record

## Change control, definition of done, CI and merge order

- [`onex-change-control-decision-log.md`](onex-change-control-decision-log.md) — ONEX Change Control — Decision Log
- [`onex-change-control-versioning-policy.md`](onex-change-control-versioning-policy.md) — ONEX Change Control — Versioning Policy
- [`dod-check-types.md`](dod-check-types.md) — DoD Check Types
- [`dod-receipt-locations.md`](dod-receipt-locations.md) — DoD Receipt Locations
- [`receipt-hashing-and-supersession.md`](receipt-hashing-and-supersession.md) — DoD Receipt Hashing, Append-Only, and Supersession
- [`ci-validation-setup.md`](ci-validation-setup.md) — CI Documentation Validation Setup
- [`merge-dependency-graph.md`](merge-dependency-graph.md) — Cross-Repo Merge Dependency Graph

## How pages here are kept

Every page in this section is written and corrected by hand: no script in this repository
writes into `reference/`. A page's `status` is the label to read. `current` means it is
meant to match the code today, `stale` that it is known to be out of date, and `deprecated`
that what it describes no longer exists. When you add a page, add it to the matching
group above; this list is maintained by hand too.

`uv run python scripts/validate.py`, run by the `validate` job in
`.github/workflows/ci.yml`, enforces these rules for every file under `reference/`, at
any depth:

- **Front matter.** `ReferenceFrontmatter` in `scripts/validate.py` requires
  `type: reference` and a `status` of `draft`, `current`, `stale` or `deprecated`. Extra
  fields are refused. This README is exempt from the front matter check only.
- **File name.** The `reference` entry in `_NAMING_PATTERNS` takes a lowercase kebab-case
  name with no date: a reference page is revised in place, and its date lives in front
  matter.
- **Links.** The broken-link check covers section READMEs as well as pages, so every link
  in this index must resolve.
- **Sanitization.** Every page, and this README, is scanned for internal ticket
  identifiers, internal hosts and addresses, private repository names, and the other
  classes listed in `scripts/sanitization_patterns.py`.
