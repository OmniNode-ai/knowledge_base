---
type: reference
status: current
date: "2026-09-02"
title: "Example Contracts"
topics:
  - omnibase-core
  - example
  - contracts
refs: []
---

<!-- Migrated from omnibase_core:examples/contracts/README.md on 2026-09-02 -->

# Example Contracts

The `examples/contracts/` directory of the omnibase_core repository contains example contract files demonstrating the ONEX contract formats.

## DB Repository Contracts

`db_repository_example.yaml`, in the `examples/contracts/` directory of the omnibase_core repository, demonstrates the v1 DB repository contract format:

- **Named parameters** (`:param`) - used in the example; positional parameters (`$N` with `param_order`) are also supported, but the two styles cannot be mixed in one operation
- **Read operations** - SELECT queries with ORDER BY for determinism
- **Write operations** - INSERT, UPDATE, DELETE with WHERE clauses
- **Model aliasing** - short names mapping to fully qualified imports
- **Pagination** - LIMIT/OFFSET with required ORDER BY

### Validation Rules

The composite validator runs five validators on a DB repository contract:

1. **Structural** - Valid identifiers, single statements
2. **SQL Safety** - Mode/verb matching, no DDL, WHERE requirements
3. **Table Access** - Only declared tables allowed
4. **Deterministic** - ORDER BY for many=true and LIMIT/OFFSET
5. **Parameters** - Named params match declarations

Two further validators, `validate_db_ownership` and `validate_db_projection`, are not part of the composite and are called separately.

### Usage

#### Individual Validators

```python
from omnibase_core.runtime.runtime_file_registry import FileRegistry
from pathlib import Path

registry = FileRegistry()
contract = registry.load(Path("examples/contracts/db_repository_example.yaml"))
```

#### Composite Validator (Recommended)

Use `validate_db_repository_contract()` to run all 5 validators in a single call.
It returns on the first failure for efficiency:

```python
from omnibase_core.validation.db import validate_db_repository_contract

result = validate_db_repository_contract(contract)
if result.is_valid:
    print(f"Contract valid: {result.summary}")
else:
    print(f"Validation failed: {result.errors}")
```

This is equivalent to calling all 5 validators in sequence:

```python
from omnibase_core.validation.db import (
    validate_db_deterministic,
    validate_db_params,
    validate_db_sql_safety,
    validate_db_structural,
    validate_db_table_access,
)

for validator in [
    validate_db_structural,
    validate_db_sql_safety,
    validate_db_table_access,
    validate_db_deterministic,
    validate_db_params,
]:
    result = validator(contract)
    if not result.is_valid:
        print(f"Failed: {result.errors}")
        break
```

## Other Contract Examples

These files are in the `examples/contracts/` directory of the omnibase_core repository.

| File | Description |
|------|-------------|
| `orchestrator_data_pipeline.yaml` | Orchestrator node contract for data pipelines |
| `reducer_metrics_aggregator.yaml` | Reducer node contract for metrics aggregation |
| `compute/` | Compute node contract examples |
| `effect/` | Effect node contract examples |
| `handlers/` | Handler contract examples |

## Contract Format Reference

### DB Repository Contract Structure

```yaml
db_repository:
  name: <repository_name>           # Unique identifier
  engine: postgres | mysql | sqlite # Database engine
  database_ref: <database_name>     # Database connection reference
  description: |                    # Human-readable description
    Multi-line description here.

  tables:                           # Allowed tables (enforced)
    - table_name

  # Note: Table matching is case-insensitive. For example, `tables: ["Users"]`
  # will match `FROM users`, `FROM USERS`, or `FROM Users` in SQL. This follows
  # PostgreSQL's default identifier case-folding behavior. Quoted identifiers
  # like `FROM "Users"` are compared case-sensitively and must match the
  # declared table name exactly.

  models:                           # Model aliases
    AliasName: module.path:ClassName

  ops:                              # Named operations
    operation_name:
      mode: read | write            # Operation type
      description: |                # Operation description
        What this operation does.
      sql: |                        # SQL with named params
        SELECT ... WHERE col = :param
      params:                       # Parameter definitions
        param_name:
          name: param_name
          param_type: string | integer | number | boolean
          required: true | false
          default: <value>          # Optional default
          ge: <min>                 # Optional: >= constraint
          le: <max>                 # Optional: <= constraint
          min_length: <n>           # Optional: string min length
          max_length: <n>           # Optional: string max length
          description: |            # Optional description
      returns:
        model_ref: AliasName        # Return type (from models)
        many: true | false          # Single vs multiple rows
```

### Parameter Types

| Type | Description | Constraints |
|------|-------------|-------------|
| `string` | Text value | `min_length`, `max_length` |
| `integer` | Whole number | `ge`, `le` |
| `number` | Decimal number | `ge`, `le` |
| `boolean` | True/false | None |

`param_type` accepts `auto`, `string`, `number`, `integer`, `float`, `boolean`, `object`, `array`, `uuid`, and `enum`; the table lists the types used in the example. A parameter can also set `nullable` and `pattern`. The `returns` block also accepts `fields`, `strict`, and `allow_select_star`, and an operation can set a `safety_policy` (`allow_delete_without_where`, `allow_update_without_where`, `allow_multi_statement`).

### Validation Errors

Common validation errors and fixes:

| Error | Cause | Fix |
|-------|-------|-----|
| `returns.many=True requires ORDER BY clause` | `many: true` without ORDER BY | Add ORDER BY clause |
| `Table '...' is not in allowed tables list` | Query uses undeclared table | Add table to `tables` list |
| `read mode requires SELECT statement` / `write mode requires INSERT, UPDATE, or DELETE statement` | SQL verb does not match `mode` | Change `mode` to match the SQL |
| `Undefined parameters in SQL` | `:param` not in params | Add parameter definition |
| `Forbidden DDL keyword` | CREATE/DROP/ALTER in SQL | Remove DDL statements |

> **Note**: Table matching is case-insensitive, so `is not in allowed tables list` errors are not caused by case differences. `tables: ["Users"]` will match `users`, `USERS`, or `Users` in SQL queries. However, quoted identifiers like `FROM "Users"` are compared case-sensitively and must match the declared table name exactly.
