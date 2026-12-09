---
type: reference
status: current
date: "2026-09-02"
title: "ONEX Contract Model Docstring Templates"
topics:
  - omnibase-core
  - docstring
  - templates
refs: []
summary: "Provides docstring templates for contract model classes, with required elements such as descriptions, attribute documentation, examples, raises sections, and validation rules in Google style. Includes separate templates for contract models, subcontracts, TypedDicts, and enums. For anyone writing or reviewing contract model documentation."
---

<!-- Migrated from omnibase_core:docs/conventions/DOCSTRING_TEMPLATES.md on 2026-09-02 -->

# ONEX Contract Model Docstring Conventions

This page describes how docstrings are written in `omnibase_core`, the core
Python package of the ONEX framework, for Pydantic models, contract models and
subcontracts. The style is Google-style: a one-line summary, an optional longer
description, then named sections such as `Attributes:` and `Example:`. Paths
below are relative to `src/omnibase_core/` in the `omnibase_core` repository.

Contract models are the Pydantic models under `models/contracts/` that a node
contract (the YAML file declaring a node's inputs, outputs and behaviour) is
validated into. Subcontracts are models under `models/contracts/subcontracts/`
that a node contract composes to add one capability (aggregation, a state
machine, and so on).

## How a docstring is laid out

1. **Module docstring.** From `models/contracts/model_backup_config.py`:

   ```python
   # SPDX-FileCopyrightText: 2025 OmniNode.ai Inc.
   # SPDX-License-Identifier: MIT

   """
   Backup Configuration Model.

   Defines backup creation, storage, and rollback procedures
   for safe side-effect operations with recovery capabilities.
   """
   ```

   The first line is a short title; the paragraph after it says what the module
   defines. The header format is covered in [ONEX file headers](onex-file-headers.md).

2. **Class and method sections.** These section headings occur in class and
   method docstrings under `models/`: `Attributes:` (one entry per public field),
   `Example:` (sometimes `Examples:`, with `>>>` doctest-style usage), `Raises:`
   (exceptions a validator or method raises), `See Also:` (related modules and
   models), `Note:` (a caveat the reader needs), and `Args:` and `Returns:` in
   method and function docstrings.

3. **Attribute entries.** An attribute entry is the field name, a colon and a
   description. The type is not repeated in the entry; it lives in the annotation.

4. **Validators.** A field validator raising `ValueError`, from
   `models/context/model_error_metadata.py` (shortened). The `check-error-raising`
   hook described below would accept
   these raises without a comment, because they sit in a `@field_validator`; the
   file adds `# error-ok:` anyway to record why a built-in exception is used:

   ```python
       @field_validator("retry_count", mode="before")
       @classmethod
       def validate_retry_count_non_negative(cls, value: int | None) -> int | None:
           """Validate that retry_count is non-negative if provided.

           Args:
               value: The retry count value or None.

           Returns:
               The validated retry count unchanged, or None.

           Raises:
               ValueError: If retry_count is not an integer or is negative.
           """
           ...
           if value < 0:
               # error-ok: Pydantic field_validator requires ValueError
               raise ValueError(f"retry_count must be >= 0, got {value}")
           return value
   ```

   Which exception a validator or method should raise is covered in
   [ONEX error handling best practices](../guides/onex-error-handling-best-practices.md).

## Where the checks live

All in the `omnibase_core` repository:

- **ruff** (`pyproject.toml`, `[tool.ruff.lint] select`): the `D` (pydocstyle)
  rules are not selected, so missing or malformed docstrings are not reported.
- **`check-ai-slop` hook** (`.pre-commit-config.yaml`, rules in
  `src/omnibase_core/contracts/aislop_default_rules.yaml`): scans the text inside
  docstrings. `rest_docstring` (ERROR) rejects reST field markers such as
  `:param`, `:type`, `:returns`, `:rtype`, `:raises`. `boilerplate_docstring`
  (WARNING) flags openers like "This module provides ...". `md_separator`
  (WARNING) flags runs of four or more `=`. The hook runs with `--strict`, which
  turns WARNING findings into a failing exit code.
- **`check-error-raising` hook** (`.pre-commit-config.yaml`,
  `scripts/validation/check_error_raising.py`): not a docstring check, but it
  decides which exceptions a `Raises:` section can name.

## Current limits

- In `omnibase_core`, ruff's `D` (pydocstyle) rules are not selected, so ruff
  does not report a missing or malformed docstring.

## Related pages

- [ONEX Pydantic best practices](../guides/onex-pydantic-best-practices.md)
- [ONEX error handling best practices](../guides/onex-error-handling-best-practices.md)
- [ONEX naming conventions](onex-naming-conventions.md)
- [ONEX file headers](onex-file-headers.md)
- [ONEX four-node architecture](../architecture/onex-four-node-architecture.md)
