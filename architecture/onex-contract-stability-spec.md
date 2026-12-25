---
type: architecture
status: accepted
date: "2026-09-02"
title: "Contract Stability Specification"
topics:
  - omnibase-core
  - contract
  - stability
  - spec
refs: []
---

<!-- Migrated from omnibase_core:docs/architecture/CONTRACT_STABILITY_SPEC.md on 2026-09-02 -->

# Contract Stability Specification

**Version**: 1.0.1
**Status**: Implemented in omnibase_core (applies to 0.47.x)
**Scope**: Cross-repository (omnibase_core, omnibase_spi, omnibase_infra, omniintelligence)

---

## Overview

This document defines the canonical specification for contract versioning, fingerprinting, and normalization. All ONEX repositories MUST conform to this specification.

---

## Contract Version Semantics

### ModelContractVersion

```python
from pydantic import BaseModel

class ModelContractVersion(BaseModel):
    """Typed semver fields for contract versioning."""
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"
```

The shipped class is frozen and strict (`extra="forbid"`, non-negative integer fields) and also provides `from_string`, `from_tuple`, comparison operators and `bump_major` / `bump_minor` / `bump_patch`. Node contracts themselves carry their `contract_version` as a `ModelSemVer`; `ModelContractVersion` is the version type of the fingerprint and stability model.

### Version Progression Rules

| Change Type | Version Bump | Example |
|-------------|--------------|---------|
| Breaking change to input/output schema | Major | 0.4.0 -> 1.0.0 |
| New optional field added | Minor | 0.4.0 -> 0.5.0 |
| Bug fix, documentation | Patch | 0.4.0 -> 0.4.1 |

### Downgrade Prevention

- Contracts MUST NOT be downgraded without an explicit opt-in: `ModelContractVersion.validate_progression(from_version, allow_downgrade=False)` raises `ModelOnexError` when the version is lower than `from_version`, and `is_downgrade_from` / `is_upgrade_from` answer the comparison directly
- Downgrades require documented rationale in the changelog

---

## Contract Normalization Pipeline

All contracts MUST be normalized before fingerprint computation. The shipped
`normalize_contract(contract, config=None)` in
`omnibase_core.contracts.contract_hash_registry` takes a Pydantic contract model (not a
dict) and a `ModelContractNormalizationConfig` that toggles each step. It converts the
model with `model_dump(mode="json")` and then applies the steps below. Defaults are
resolved when the Pydantic model is built, so the dump already contains them;
`normalize_contract` does not run a separate resolve-defaults step.

### Step 1: Remove Null Values

```python
def remove_nulls(contract: dict) -> dict:
    """Recursively remove None/null values."""
    return {k: remove_nulls(v) if isinstance(v, dict) else v
            for k, v in contract.items() if v is not None}
```

The shipped implementation also recurses into lists and omits nested dicts that become empty after null removal; empty lists are kept.

### Step 2: Canonical Ordering

```python
def canonical_order(contract: dict) -> dict:
    """Alphabetically sort all keys recursively."""
    return {k: canonical_order(v) if isinstance(v, dict) else v
            for k, v in sorted(contract.items())}
```

### Step 3: Stable Serialization

```python
import json

def stable_serialize(contract: dict) -> str:
    """JSON serialize with sorted keys, no whitespace."""
    return json.dumps(contract, sort_keys=True, separators=(",", ":"))
```

### Full Pipeline

```python
from omnibase_core.contracts.contract_hash_registry import normalize_contract

normalized: str = normalize_contract(contract_model)  # contract_model: a Pydantic contract model
```

---

## Fingerprint Specification

### Format

```text
<semver>:<sha256-first-12-hex-chars>
```

**Example**: `0.4.0:8fa1e2b4c9d1`

**Format Rationale**: The `semver:hash` format provides both human-readable version context and cryptographic integrity verification in a single compact identifier. The colon separator ensures unambiguous parsing since colons cannot appear in semver or hex strings.

### Computation

```python
from omnibase_core.contracts.contract_hash_registry import compute_contract_fingerprint

fingerprint = compute_contract_fingerprint(contract_model)  # a ModelContractFingerprint
str(fingerprint)  # "<semver>:<hash_prefix>"
```

`compute_contract_fingerprint(contract, config=None, include_normalized_content=False)` reads the contract's `contract_version` attribute (a string, a `ModelContractVersion`, or any object with `major`, `minor` and `patch`; it defaults to `0.0.0`), normalizes the contract, hashes it with SHA-256 and keeps the first `hash_length` hex characters (8 to 64, default 12) from the config. The returned `ModelContractFingerprint` carries `version`, `hash_prefix`, `full_hash`, `computed_at` and, on request, `normalized_content`.

### Stability Guarantees

| Guarantee | Scope |
|-----------|-------|
| Same contract -> same fingerprint | Within Python version |
| Same contract -> same fingerprint | Across Python minor versions (3.12 and later) |
| Same contract -> same fingerprint | Across OS platforms |
| Normalization is idempotent | `normalize(normalize(c)) == normalize(c)` |

### Collision Analysis

The fingerprint uses 12 hexadecimal characters (48 bits) from SHA-256:

- **Unique combinations**: 2^48 = 281,474,976,710,656 (~281 trillion)
- **Birthday paradox threshold**: ~20 million contracts before 50% collision probability
- **Practical safety**: For typical deployments with <100,000 contracts, collision probability is negligible (<0.002%)
- **Mitigation**: Version prefix ensures collisions only matter within same semver, further reducing practical risk

#### Detailed Collision Probability Table

| Contract Count | Collision Probability | Risk Level |
|----------------|----------------------|------------|
| 1,000 | 0.00000018% | Negligible |
| 10,000 | 0.000018% | Negligible |
| 100,000 | 0.0018% | Very Low |
| 1,000,000 | 0.18% | Low |
| 20,000,000 | 50% | Birthday paradox threshold |

### Security Considerations

#### Hash Truncation Trade-offs

The 12-character (48-bit) hash truncation balances:

1. **Human readability**: Short enough for display in logs and UIs
2. **Collision resistance**: Sufficient for typical deployment sizes
3. **Space efficiency**: Compact for storage in metadata fields

#### When Full Hash is Recommended

For high-security scenarios, use `--verbose` flag to access the complete 64-character SHA256:

```bash
uv run python scripts/compute_contract_fingerprint.py contract.yaml --verbose
```

**Recommended for**:
- Cross-repository contract synchronization
- Long-term archival and auditing
- Compliance environments requiring cryptographic verification
- Environments with >100,000 contracts

#### What Fingerprints Are NOT Suitable For

Fingerprints are designed for **drift detection**, not cryptographic security:

| Use Case | Fingerprint Suitable? | Alternative |
|----------|----------------------|-------------|
| Drift detection | Yes | - |
| Cache invalidation | Yes | - |
| Debugging contract changes | Yes | - |
| Cryptographic signatures | **No** | Use GPG/PGP signing |
| Authentication/authorization | **No** | Use proper auth tokens |
| Tamper-proof verification | **No** | Use digital signatures |

### Fingerprint Regeneration

When contract content changes, fingerprints MUST be regenerated:

```bash
# Compute new fingerprint
uv run python scripts/compute_contract_fingerprint.py path/to/contract.yaml

# Update contract YAML with new fingerprint value
# Then validate
uv run python scripts/compute_contract_fingerprint.py path/to/contract.yaml --validate
```

To regenerate the fingerprints of many contracts at once, use `scripts/regenerate_fingerprints.py` (run it with `--help` for its options).

### Fingerprint Location

A fingerprint is carried by the `ModelContractFingerprint` model. Plan and ticket contracts also have a `contract_fingerprint` field, and `ContractHashRegistry` stores fingerprints by contract name.

---

## Contract Hash Registry

### Location

`src/omnibase_core/contracts/contract_hash_registry.py`

### API

```python
class ContractHashRegistry:
    """Stores deterministic SHA256 fingerprints for loaded contracts."""

    def register(self, contract_name: str, fingerprint: ModelContractFingerprint | str) -> None:
        """Register a contract fingerprint."""

    def lookup(self, contract_name: str) -> ModelContractFingerprint | None:
        """Look up a contract fingerprint."""

    def verify(self, contract_name: str, expected: ModelContractFingerprint | str) -> bool:
        """Verify a contract matches expected fingerprint."""

    def detect_drift(self, contract_name: str, computed: ModelContractFingerprint | str) -> ModelDriftResult:
        """Detect if contract has drifted from registered fingerprint."""
```

`detect_drift` returns a `ModelDriftResult` with `has_drift`, a `drift_type` and `details`. The registry also offers `register_from_contract`, `lookup_string`, `detect_drift_from_contract`, `unregister` and `to_dict` / `from_dict`. It is not thread-safe.

### Use Cases

```text
| Use Case            | Method         |
|---------------------|----------------|
| Migration debugging | detect_drift() |
| Contract loading    | verify()       |
| Registration        | register()     |
```

---

## Validation Phases

The phases below are design intent. omnibase_core does not implement them as a single phase-ordered pipeline; the fingerprint steps above are the shipped part.

### Phase 1: Structural Validation

- Schema compliance (Pydantic)
- Required fields present
- Type correctness

### Phase 2: Semantic Validation

- Field value ranges
- Enum membership
- Cross-field constraints

### Phase 3: Capability Validation

- Required capabilities declared
- Capabilities supported by runtime
- No conflicting capabilities

### Phase 4: Fingerprint Computation

- Normalize contract
- Compute fingerprint
- Register in hash registry

### Error Format

As a design intent, validation errors would use this format (in omnibase_core, errors are raised as `ModelOnexError` carrying an `EnumCoreErrorCode`, for example `VALIDATION_ERROR`):

```text
ERR_CODE: message (path.to.field)
```

**Illustrative examples** (these codes are not defined in omnibase_core):

```text
CONTRACT_INVALID_TYPE: Expected string (input.name)
CONTRACT_MISSING_FIELD: Required field missing (output.result)
CONTRACT_UNSUPPORTED_CAPABILITY: Capability not available (capabilities[0])
```

---

## Cross-Repository Usage

### omnibase_core (Source of Truth)

> **Note**: Protocol definitions are Core-native in `omnibase_core.protocols`.

- Owns contract fingerprinting (`compute_contract_fingerprint`, `ContractHashRegistry`)
- Provides `ServiceContractValidator`, a concrete class that implements the SPI `ProtocolComplianceValidator`

### omnibase_spi

- Extends Core protocols for cross-service use
- Depends on Core (not the reverse)

### omnibase_infra

- No use of core's `ContractHashRegistry` or `compute_contract_fingerprint` was found; its Postgres repository runtime computes its own private contract fingerprint

### omniintelligence

- No use of core's `ContractHashRegistry` or `compute_contract_fingerprint` was found

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2025-12-03 | Initial specification |
| 1.0.1 | 2025-12-12 | Added security considerations, collision probability table, regeneration procedures |

---

## References

- [ONEX Four-Node Architecture](onex-four-node-architecture.md)
- `scripts/compute_contract_fingerprint.py` and `scripts/regenerate_fingerprints.py` in omnibase_core - CLI tools for fingerprints
