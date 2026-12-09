---
type: reference
status: current
date: "2026-09-02"
title: "ONEX Naming Conventions"
topics:
  - omnibase-core
  - naming
  - conventions
refs: []
---

<!-- Migrated from omnibase_core:docs/conventions/NAMING_CONVENTIONS.md on 2026-09-02 -->

# ONEX Naming Conventions

This page lists naming rules that the ONEX packages check in code: event bus topic names, contract fingerprints, class names and file names. Each section names the module that holds the rule, so you can read the rule where it is enforced. The examples come from `omnibase_core` and `omnibase_infra`.

## Topic Naming

The topic-name rules live in `omnibase_core.utils.util_topic_suffix` (the regular expression `TOPIC_SUFFIX_PATTERN` and `check_topic_suffix`) and are exposed by `omnibase_core.validation.validator_topic_suffix`. The validator accepts names of this form:

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

In that form, the first segment is `onex`; `{kind}` is one of `cmd` (a command), `evt` (an event), `dlq` (a dead-letter queue), `intent` or `snapshot`; the last segment is `v` followed by an integer of 1 or more. The whole name must be lowercase; the validator rejects an uppercase name instead of lowercasing it.

```python
from omnibase_core.validation.validator_topic_suffix import (
    is_valid_topic_suffix,
    parse_topic_suffix,
    validate_topic_suffix,
)

result = validate_topic_suffix("onex.evt.omnimemory.intent-stored.v1")
result.is_valid        # True
result.parsed.kind     # 'evt'

parts = parse_topic_suffix("onex.evt.omnimemory.intent-stored.v1")
parts.producer, parts.event_name, parts.version   # ('omnimemory', 'intent-stored', 1)

is_valid_topic_suffix("dev.onex.evt.omnimemory.intent-stored.v1")   # False
```

The `omnibase_infra.topics` package states that environment isolation is enforced through envelope identity and consumer group naming, not through the topic name.

A node declares its topics in its contract YAML, under `event_bus.subscribe_topics` and `event_bus.publish_topics`, not as string literals in Python. From `omnibase_infra`'s `nodes/node_architecture_validator/contract.yaml`:

```yaml
event_bus:
  version: {major: 0, minor: 1, patch: 0}
  subscribe_topics:
    - onex.cmd.platform.architecture-validate.v1
  publish_topics:
    - onex.evt.platform.architecture-validated.v1
```

In `omnibase_core`, `validation/validator_hardcoded_topics.py` checks that topic names are not hard-coded in application code.

Platform topics owned by `omnibase_infra` (registration, introspection, heartbeats and similar) are defined in `omnibase_infra.topics.platform_topic_suffixes`; see the [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md).

## Fingerprint Format

A contract fingerprint identifies one exact version of a contract's content:

```text
<semver>:<first N hex characters of SHA-256>
```

for example `1.0.0:8fa1e2b4c9d1`. `compute_contract_fingerprint` in `omnibase_core.contracts.contract_hash_registry` normalizes the contract (defaults filled in, nulls removed, keys in canonical order), hashes it, and returns a `ModelContractFingerprint`. `str()` of the result gives the `<semver>:<hash_prefix>` form, and `ModelContractFingerprint.from_string()` parses it back.

```python
from omnibase_core.contracts.contract_hash_registry import compute_contract_fingerprint
from omnibase_core.models.contracts.model_contract_normalization_config import (
    ModelContractNormalizationConfig,
)

fingerprint = compute_contract_fingerprint(contract_model)  # a Pydantic contract model
str(fingerprint)  # e.g. "1.0.0:8fa1e2b4c9d1"

longer = compute_contract_fingerprint(
    contract_model, config=ModelContractNormalizationConfig(hash_length=16)
)
```

The prefix length defaults to 12 hex characters (48 bits) and `hash_length` accepts 8 to 64. The hash prefix is lowercase hexadecimal; the full 64-character hash is kept in `full_hash`.

## Class Naming

`NamingConventionChecker` in `omnibase_core.validation.checker_naming_convention` checks that class names are PascalCase and function names snake_case, and also flags class names containing generic words (`Manager`, `Handler`, `Helper`, `Utility`, `Util`, `Service`, `Controller`, `Processor`, `Worker`). Classes ending in `Error` or `Exception`, and classes in `errors/`, `handlers/` or `services/` directories, are exempt from that word check.

In `omnibase_core`, the class prefix follows the file's directory. The rules are `NAMING_RULES` in `scripts/validate_class_naming.py`, run by the `naming-conventions` CI job and a pre-push hook:

| Directory and file | Class name |
|--------------------|------------|
| `models/model_*.py` | `Model*` (Pydantic data models) |
| `enums/enum_*.py` | `Enum*` |
| `protocols/protocol_*.py` | `Protocol*` |
| `services/service_*.py` | `Service*` |
| `utils/util_*.py` | `Util*` |
| `nodes/node_*.py`, `infrastructure/node_*.py` | `Node*` |
| `mixins/mixin_*.py` | `Mixin*` |
| `errors/exception_*.py` | `*Error` |

The script carries a list of named exceptions for older classes; new code follows the rules.

## File Naming

In `omnibase_core`, the `validate-file-naming-conventions` pre-push hook runs the file-name check through the `node_naming_convention_check_compute` node, in warning mode. Some of the directory prefixes the check uses for files under `src/omnibase_core/`:

| Directory | Allowed prefixes |
|-----------|------------------|
| `constants/` | `constants_` |
| `decorators/` | `decorator_` |
| `enums/` | `enum_` |
| `errors/` | `error_`, `exception_` |
| `mixins/` | `mixin_` |
| `models/` | `model_` |
| `nodes/` | `node_` |
| `protocols/` | `protocol_` |
| `services/` | `service_` |
| `types/` | `typed_dict_`, `type_`, `converter_` |
| `utils/` | `util_` |
| `validation/` | `validator_`, `checker_` |

Two details matter:

- The rule keys on the first directory after `omnibase_core/`. `models/cli/model_cli.py` follows the `models` rule, not the `cli` rule.
- `__init__.py`, `conftest.py` and `py.typed` are always allowed (`ALLOWED_FILES`), and so is any module whose name starts with `_` (`ALLOWED_FILE_PREFIXES`).

`omnibase_infra` has its own conventions; see [omnibase_infra naming conventions](omnibase-infra-naming-conventions.md).

## Current limits

- In `omnibase_core`, the file-name check runs as a pre-push hook in warning mode.

## Related Documentation

- **Pydantic Best Practices**: [onex-pydantic-best-practices.md](../guides/onex-pydantic-best-practices.md)
- **Version Semantics**: [onex-version-semantics.md](onex-version-semantics.md)
- **Error Handling**: [onex-error-handling-best-practices.md](../guides/onex-error-handling-best-practices.md)
- **Contract System**: [onex-contract-system.md](../architecture/onex-contract-system.md)
- **Event-Driven Architecture**: [onex-event-driven-architecture.md](../architecture/onex-event-driven-architecture.md)
- **omnibase_infra Topic Taxonomy**: [omnibase-infra-topic-taxonomy.md](omnibase-infra-topic-taxonomy.md)
