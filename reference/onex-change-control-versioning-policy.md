---
type: reference
status: current
date: "2026-09-02"
title: "ONEX Change Control — Versioning Policy"
topics: [occ, versioning, semver, schemas]
refs: []
---

> **Source**: onex_change_control `docs/VERSIONING_POLICY.md`. Migrated to the knowledge base 2026-09-02.

# Versioning Policy

This document defines the versioning policy for the `onex-change-control` package and its schema artifacts.

`onex-change-control` is being retired per the `omnibase_core` layer contract; the versioning rules below now apply to the contract schema as carried by `omnibase_core`.

## Package Version vs. Schema Version

The package version (defined in `pyproject.toml`) and schema version (used in YAML files) follow a **1:1 mapping**:

- **Package version `1.0.0`** → **Schema version `1.0.0`**
- **Package version `1.1.0`** → **Schema version `1.1.0`**
- **Package version `2.0.0`** → **Schema version `2.0.0`**

### Current Versions

- **Package version**: `0.5.1` (`pyproject.toml`, verified 2026-08-25)
- **Schema version**: `1.0.0` (current schema format)

**Note**: In practice the 1:1 mapping above has not held — the package has moved from
`0.1.0` to `0.5.1` across several minor releases while the schema version has stayed at
`1.0.0` the whole time (no schema-breaking change has shipped yet). Treat the 1:1 mapping
as the *rule for when a schema-breaking change ships*, not as a claim that the two numbers
move in lockstep on every release.

## Semantic Versioning (SemVer)

Both package and schema versions follow [Semantic Versioning 2.0.0](https://semver.org/):

- **MAJOR.MINOR.PATCH** (e.g., `1.2.3`)
- **MAJOR**: Breaking changes (incompatible API or schema changes)
- **MINOR**: New features (backward-compatible)
- **PATCH**: Bug fixes (backward-compatible)

## Schema Version Policy

### Breaking Changes (Major Version Bump)

A major version bump is required when:

1. **Field removal**: Removing a required or optional field from a model
2. **Field type changes**: Changing a field's type (e.g., `str` → `int`)
3. **Enum value removal**: Removing an enum value
4. **Required field addition**: Adding a new required field (makes existing YAML invalid)
5. **Validation rule changes**: Making validation stricter (e.g., adding new required constraints)

### Non-Breaking Changes (Minor/Patch Version Bump)

These changes are backward-compatible:

1. **Optional field addition**: Adding a new optional field
2. **Enum value addition**: Adding new enum values
3. **Validation relaxation**: Making validation less strict
4. **Documentation improvements**: Clarifying field descriptions
5. **Bug fixes**: Fixing validation bugs that incorrectly rejected valid data

## Version Mapping Examples

| Package Version | Schema Version | Notes |
|----------------|---------------|-------|
| `0.1.0` | `1.0.0` | Pre-release package, stable schema |
| `0.5.1` | `1.0.0` | Current live version (2026-08-25) — schema unchanged since `0.1.0` |
| `1.0.0` | `1.0.0` | First stable release |
| `1.1.0` | `1.1.0` | New optional fields added |
| `1.1.1` | `1.1.1` | Bug fix in validation |
| `2.0.0` | `2.0.0` | Breaking change (field removed) |

## Schema Immutability

Once a schema version is released:

- **Field names are immutable** within that version line
- **Enum values are immutable** within that version line
- **Required/optional status is immutable** within that version line

This ensures that downstream consumers can rely on stable schema contracts.

## Migration Strategy

When a breaking change is required:

1. **Release new major version** (e.g., `2.0.0`)
2. **Document migration guide** in `CHANGELOG.md`
3. **Maintain backward compatibility** in validation tooling (support both versions)
4. **Provide deprecation period** for old version (if applicable)

## Downstream Consumption

As of the `omnibase_core` and `omnibase_infra` development heads, no OmniNode repository declares `onex-change-control` as a dependency. Ticket contracts are validated by `omnibase_core.models.ticket.model_ticket_contract.ModelTicketContract`, so consumers move with their pinned `omnibase-core` version.

## References

- [Semantic Versioning 2.0.0](https://semver.org/)
- [Drift Control System](../architecture/drift-control-system.md)
