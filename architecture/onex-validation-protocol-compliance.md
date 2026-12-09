---
type: architecture
status: accepted
date: "2026-09-02"
title: "Validation Protocol Compliance"
topics:
  - omnibase-core
  - validation
  - protocol
  - compliance
refs: []
---

<!-- Migrated from omnibase_core:docs/architecture/VALIDATION_PROTOCOL_COMPLIANCE.md on 2026-09-02 -->

# Validation Protocol Compliance

Reviewed against `omnibase_core` 0.47.

This document describes the validation domain's protocol compliance with Core-native validation protocols.

> **Note (v0.3.6+)**: The `omnibase_spi` dependency was removed in v0.3.6 as part of
> the dependency inversion refactoring. SPI now depends on Core (not the reverse).
> Protocol definitions are now Core-native in `omnibase_core.protocols`.
> References to `omnibase_spi` protocols in this document are preserved for historical
> context but should be understood as referring to the current `omnibase_core.protocols`
> module. See the Import Compatibility Matrix for
> current import paths.

## Overview

The omnibase_core validation domain implements two key protocols (now Core-native):

1. **ProtocolComplianceValidator** - Implemented by `ServiceContractValidator`
2. **ProtocolQualityValidator** - Core-native protocol for quality validation. `ServiceProtocolAuditor` offers the quality-validation methods listed below, but does not yet provide the `validate_quality` method the protocol declares (see the note under ServiceProtocolAuditor).

This provides standardized interfaces for validation operations across the ONEX ecosystem while maintaining backward compatibility with existing functionality.

## Protocol Implementations

### ServiceContractValidator

**File**: `src/omnibase_core/services/service_contract_validator.py`

**Implements**: `ProtocolComplianceValidator` (Core-native in `omnibase_core.protocols`)

#### Protocol Attributes

- `onex_standards: ProtocolONEXStandards | None` - ONEX naming and architectural standards
- `architecture_rules: ProtocolArchitectureCompliance | None` - Architecture compliance rules
- `custom_rules: list[ProtocolComplianceRule]` - Custom validation rules
- `strict_mode: bool` - Enable strict validation mode (default: False)

#### Protocol Methods

| Method | Status | Description |
|--------|--------|-------------|
| `validate_file_compliance()` | ✅ Implemented | Validate file compliance with ONEX standards |
| `validate_repository_compliance()` | ✅ Implemented | Validate entire repository compliance |
| `validate_onex_naming()` | ✅ Implemented | Validate ONEX naming conventions |
| `validate_architecture_compliance()` | ✅ Implemented | Validate architecture compliance |
| `validate_directory_structure()` | ✅ Implemented | Validate repository directory structure |
| `validate_dependency_compliance()` | ✅ Implemented | Validate dependency compliance |
| `aggregate_compliance_results()` | ✅ Implemented | Aggregate compliance results |
| `add_custom_rule()` | ✅ Implemented | Add custom compliance rule |
| `configure_onex_standards()` | ✅ Implemented | Configure ONEX standards |
| `get_compliance_summary()` | ✅ Implemented | Get compliance summary |

#### Existing Methods (Backward Compatible)

All existing methods remain unchanged and fully functional:

- `validate_contract_yaml()` - Validate YAML contracts
- `validate_model_compliance()` - Validate model code compliance
- `validate_contract_file()` - Validate contract from file

### ServiceProtocolAuditor

**File**: `src/omnibase_core/services/service_protocol_auditor.py`

**Related protocol**: `ProtocolQualityValidator` (Core-native in `omnibase_core.protocols`). The protocol currently declares a single method, `async validate_quality(file_path, content=None)`, which `ServiceProtocolAuditor` does not define, so an `isinstance()` check against the protocol is false. Use the auditor's own methods listed below rather than the protocol type.

#### Protocol Attributes

- `standards: ProtocolQualityStandards | None` - Quality standards configuration
- `enable_complexity_analysis: bool` - Enable complexity analysis (default: True)
- `enable_duplication_detection: bool` - Enable duplication detection (default: True)
- `enable_style_checking: bool` - Enable style checking (default: True)

#### Protocol Methods

| Method | Status | Description |
|--------|--------|-------------|
| `validate_file_quality()` | ✅ Implemented | Validate file quality metrics |
| `validate_directory_quality()` | ✅ Implemented | Validate directory quality |
| `calculate_quality_metrics()` | ✅ Implemented | Calculate quality metrics |
| `detect_code_smells()` | ✅ Implemented | Detect code smells |
| `check_naming_conventions()` | ✅ Implemented | Check naming conventions |
| `analyze_complexity()` | ✅ Implemented | Analyze code complexity |
| `validate_documentation()` | ✅ Implemented | Validate documentation quality |
| `suggest_refactoring()` | ✅ Implemented | Suggest refactoring opportunities |
| `configure_standards()` | ✅ Implemented | Configure quality standards |
| `get_validation_summary()` | ✅ Implemented | Get validation summary |

#### Existing Methods (Backward Compatible)

All existing methods remain unchanged and fully functional:

- `check_current_repository()` - Audit current repository
- `check_against_spi()` - Compare this repository's protocols with those in a local checkout of the SPI repository (default path `../omnibase_spi`); it reads files and does not import SPI
- `audit_ecosystem()` - Comprehensive ecosystem audit

## Usage Examples

### Using ServiceContractValidator

```python
from omnibase_core.services.service_contract_validator import ServiceContractValidator
# v0.3.6+: Core-native protocol imports
from omnibase_core.protocols import ProtocolComplianceValidator

# Create validator with protocol compliance
validator = ServiceContractValidator(strict_mode=True)

# Use as protocol type
compliance_validator: ProtocolComplianceValidator = validator

# Use existing methods (backward compatible)
result = validator.validate_contract_yaml(yaml_content, "effect")
print(f"Valid: {result.is_valid}, Score: {result.score}")

# Add custom rules
# validator.add_custom_rule(custom_rule)

# Protocol methods are implemented; validate_file_compliance is async
report = await validator.validate_file_compliance("path/to/file.py")
```

### Using ServiceProtocolAuditor

```python
from omnibase_core.services.service_protocol_auditor import ServiceProtocolAuditor
# v0.3.6+: Core-native protocol imports

# Create auditor
auditor = ServiceProtocolAuditor(
    enable_complexity_analysis=True,
    enable_duplication_detection=True
)

# Use existing methods (backward compatible)
result = auditor.check_current_repository()
print(f"Protocols found: {result.protocols_found}")
print(f"Duplicates: {result.duplicates_found}")

# Quality methods are implemented; validate_file_quality is async
report = await auditor.validate_file_quality("path/to/file.py")
```

## Protocol Compliance Testing

> **Note (v0.3.6+)**: The protocol compliance tests were updated in v0.3.6 when
> protocol definitions moved from `omnibase_spi` to `omnibase_core.protocols`.
> The unit tests for the validation domain are in `tests/unit/validation/`
> (`test_contract_validator.py` and `test_protocol_auditor.py`).

### Running Tests

```bash
# Run all validation tests (verify backward compatibility)
uv run pytest tests/unit/validation/ -v
```

## Implementation Status

### Current State

- Protocol interfaces implemented
- Protocol attributes added
- Configuration methods implemented
- Backward compatibility maintained
- All protocol methods are implemented; `validate_file_compliance` and `validate_file_quality` are async and return report objects

## Migration Guide

### For Existing Code

No changes required! All existing code continues to work:

```python
# This still works exactly as before
validator = ServiceContractValidator()
result = validator.validate_contract_yaml(yaml_content)
```

### For New Code Using Protocols

```python
# New code can use protocol types for flexibility
# v0.3.6+: Core-native protocol imports
from omnibase_core.protocols import ProtocolComplianceValidator

def validate_with_protocol(validator: ProtocolComplianceValidator) -> None:
    """Works with any ProtocolComplianceValidator implementation."""
    # Protocol methods (validate_contract_yaml is on the concrete
    # ServiceContractValidator, not on the protocol)
    report = await validator.validate_file_compliance("file.py")
```

## Design Decisions

### Backward Compatibility

All changes are purely additive:
- No existing methods modified
- No existing signatures changed
- Optional parameters added with defaults

### Type Annotations

Protocol attributes use union types with None to indicate optional dependencies:
```python
self.onex_standards: ProtocolONEXStandards | None = None
```

This allows:
- Gradual adoption of protocol features
- Flexibility in configuration
- Clear indication of optional vs required

## Benefits

1. **Standardization**: Consistent interfaces across ONEX ecosystem
2. **Interoperability**: Validators can be used polymorphically
3. **Evolution**: Room for future enhancements without breaking changes
4. **Testing**: Protocol compliance is verifiable
5. **Documentation**: Clear contracts for implementers and users

## See Also

- Contract Validator
- Protocol Auditor
- Import Compatibility Matrix - Current import paths for protocols
- Protocol Architecture - Comprehensive protocol documentation

> **Note (v0.3.6+)**: Protocol definitions are now Core-native in `omnibase_core.protocols`.
> SPI depends on Core for protocol definitions. See the Import Compatibility Matrix for
> the current import paths.
