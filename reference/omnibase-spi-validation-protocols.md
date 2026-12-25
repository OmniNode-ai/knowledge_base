---
type: reference
status: current
date: "2026-09-01"
title: "omnibase_spi Validation Protocols"
topics:
  - omnibase_spi
  - validation
  - protocols
refs: []
---

# Validation Protocols

Protocol interface definitions for ONEX validation nodes.

## What This Module Is

`omnibase_spi.protocols.validation` is a **pure protocol module**: every
public name is a `typing.Protocol` decorated with `@runtime_checkable`, with
`...` method bodies. It contains **no concrete implementations, no runtime
validation engine, and no concrete decorators** — consistent with the rest of
`omnibase_spi` and the repo's protocol-only rule (see the root
``CLAUDE.md`` (in the omnibase_spi repository) and
[Dependency Direction](../architecture/omnibase-spi-dependency-direction.md)):
SPI defines the contracts. No concrete implementation of these
validation-node protocols ships in the platform repositories today; the node
names in the table below are the intended implementers. `omnibase_core`
carries its own validation utilities and a separate `ProtocolValidator`.

## What's In This Module

Seven validation protocols: five tied to a named ONEX node archetype, and two
generic ones (a protocol-conformance validator and a validation-rule provider):

| Protocol | Node archetype | Purpose |
|---|---|---|
| `ProtocolImportValidator` | `NodeImportValidatorCompute` | Import/dependency validation |
| `ProtocolQualityValidator` | `NodeQualityValidatorEffect` | Code quality and complexity |
| `ProtocolComplianceValidator` | `NodeComplianceValidatorReducer` | ONEX naming/architecture compliance |
| `ProtocolValidationOrchestrator` | `NodeValidationOrchestratorOrchestrator` | Coordinates the three above |
| `ProtocolValidator` | — | Generic "does X implement protocol Y" check |
| `ProtocolValidationProvider` | — | Session-based validation-rule management |
| `ProtocolConstraintValidator` | `NodeConstraintValidatorCompute` | Execution-constraint conflict detection |

Full signatures, data-protocol shapes (`ProtocolValidationResult`,
`ProtocolComplianceReport`, `ProtocolQualityReport`, etc.), and usage
examples are documented in
``docs/api-reference/VALIDATION.md`` (in the omnibase_spi repository).

## Quick Start

```python
from omnibase_spi.protocols.validation import ProtocolValidator

async def check(implementation: object, protocol: type) -> bool:
    validator: ProtocolValidator = get_validator()  # from your own implementation repo
    result = await validator.validate_implementation(implementation, protocol)
    if not result.is_valid:
        for error in result.errors:
            print(f"  - [{error.severity}] {error.error_type}: {error.message}")
    return result.is_valid
```

`get_validator()` above is a placeholder for your own implementation of
`ProtocolValidator` — this module never instantiates anything itself.

## Import Path

Import from the domain package, not individual submodules:

```python
from omnibase_spi.protocols.validation import (
    ProtocolComplianceValidator,
    ProtocolConstraintValidator,
    ProtocolImportValidator,
    ProtocolQualityValidator,
    ProtocolValidationOrchestrator,
    ProtocolValidationProvider,
    ProtocolValidator,
)
```

## See Also

- `API Reference: Validation` (in the omnibase_spi repository) — full protocol reference
- [Dependency Direction](../architecture/omnibase-spi-dependency-direction.md) — what SPI may import and what may import SPI
- `Exceptions` (in the omnibase_spi repository) — SPI exception hierarchy
