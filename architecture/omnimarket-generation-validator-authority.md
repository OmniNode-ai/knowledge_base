---
type: architecture
status: accepted
date: "2026-09-01"
title: "OmniMarket Generation Validator Authority"
topics:
  - omnimarket
  - generation
  - validation
refs: []
---

<!-- Migrated from omnimarket:docs/migrations/sea-generation-validator-authority.md on 2026-09-01 -->

# SEA Generation: Canonical Validator Authority Boundary

This document names the single canonical validator authority that
`node_generation_consumer` invokes when validating generated ONEX node packages,
and records the invocation path. It is the Phase 1 gate output for the SEA ->
canonical migration: the validator authority must be named before the
model-class-name check is ported into it.

`node_generation_consumer` **invokes** canonical validators; it does **not**
become the long-term owner of validation logic. Validation logic lives in the
validator platform (aligns with validator-standardization). This boundary keeps
the generation node a thin coordinator and the validator platform the single
authoritative home for reusable checks.

## Canonical validator authority

**Authority:** the **omnibase_core validation platform**, package
`omnibase_core.validation`.

| Authority surface | File-path citation |
| --- | --- |
| Validator platform package (the authority) | `omnibase_core/src/omnibase_core/validation/__init__.py` |
| Unified suite facade | `ServiceValidationSuite` -- `omnibase_core/src/omnibase_core/services/service_validation_suite.py` |
| Contract-validation engine (model-level checks) | `ValidatorContractLinter` -- `omnibase_core/src/omnibase_core/validation/validator_contract_linter.py` |
| Directory-level contract validation function | `validate_contracts_directory` -- `omnibase_core/src/omnibase_core/validation/validator_contracts.py` |
| Shared base for all platform validators | `ValidatorBase` -- `omnibase_core/src/omnibase_core/validation/validator_base.py` |

The model-class-name check (a generated node's contract must reference a model
class that exists in the declared model namespace) is a **contract-level** check.
Its canonical home is the contract linter module, which already owns the
contract-level model checks -- see `_validate_model_prefix`
(`validator_contract_linter.py`), the existing check that the `input_model` /
`output_model` declared in a contract follow the `Model*` convention. The
model-class-existence check lives alongside it in the same module as the
function `validate_model_class_existence`, not in `node_generation_consumer`.

## The authority is wired (not just present)

The validator platform is enforced as a gate, not advisory detection:

- **CLI surface.** `onex validate` routes into the platform facade
  `ServiceValidationSuite` -- `omnibase_core/src/omnibase_core/cli/cli_commands.py`
  (`from omnibase_core.validation.validator_cli import ServiceValidationSuite`,
  `suite = ServiceValidationSuite()`).
- **Pre-commit.** Contract validation is a pre-commit hook:
  `validate-contracts` (`ONEX Contract Validation`) in
  `omnibase_core/.pre-commit-config.yaml`, which scans `contract.yaml` files.
  Naming conventions run as pre-push hooks from the same repository
  (`scripts/validate_class_naming.py` and
  `python -m omnibase_core.nodes.node_naming_convention_check_compute.runtime_naming_convention_check`).
- **CI.** Platform validators run as required CI gates, e.g.
  `omnibase_core/.github/workflows/check-handshake.yml`
  (`python -m omnibase_core.nodes.node_requirements_consumer_check_compute.runtime_requirements_consumer_check`,
  `... node_rollup_coverage_check_compute.runtime_rollup_coverage_check`) and the cross-repo / DB validation workflows
  under `omnibase_core/.github/workflows/`.

## Invocation path -- how `node_generation_consumer` calls the authority

Generation lives in
`omnimarket/src/omnimarket/nodes/node_generation_consumer/`. The contract /
schema validation step is the in-handler `_validate_generation`
(`handlers/handler_generation_consumer.py`), invoked from the generation attempt
loop. It runs three local checks -- `_check_contract_schema`,
`_check_handler_syntax`, `_check_handler_security`. When the contract and the
handler both parse, it then calls `_check_model_class_existence`, which delegates
to `omnibase_core.validation.validator_contract_linter.validate_model_class_existence`
and converts the returned `ModelValidationIssue` list into the node's `errors` /
`checks_passed` verdict (a passing check adds `model_classes`). The behavioural
checks in `semantic_validation.py` stay node-local. The node never re-implements
the model-class check.

This keeps the validator platform the single authority: `node_generation_consumer`
is a caller of `omnibase_core.validation`, and reusable checks (including the
model-class-existence check) live in the contract linter module, where the
existing contract-level model checks already live.

## Gate status

- Validator authority named with file-path citation: **yes** (table above).
- Invocation path documented: **yes** (section above).
- No new validator platform logic created here: **correct** -- this is a name-only
  gate. The model-class-existence check lives in the contract linter module of
  `omnibase_core.validation` and is invoked from the generation node.
