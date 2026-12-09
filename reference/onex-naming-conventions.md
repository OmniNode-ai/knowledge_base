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

This page lists the naming rules that the ONEX packages check in code: event bus topic names, handler types, event subscriptions, contract fingerprints, class names and file names. Each section names the module that holds the rule, so you can read the rule where it is enforced. The examples come from `omnibase_core` and `omnibase_infra`.

---

## Table of Contents

1. [Topic Naming](#topic-naming)
2. [Handler Types](#handler-types)
3. [Event Subscriptions](#event-subscriptions)
4. [Fingerprint Format](#fingerprint-format)
5. [Class Naming](#class-naming)
6. [File Naming](#file-naming)

---

## Topic Naming

### Format

The topic-name validator accepts a name only if it has exactly five dot-separated segments:

```text
onex.{kind}.{producer}.{event-name}.v{n}
```

| Segment | Rule |
|---------|------|
| `onex` | Fixed first segment. |
| `{kind}` | One of `cmd` (a command), `evt` (an event), `dlq` (a dead-letter queue), `intent`, `snapshot`. |
| `{producer}` | The service that owns the topic, in kebab-case (lowercase letters, digits and single hyphens, starting with a letter and not ending with a hyphen). |
| `{event-name}` | What the message is, in kebab-case. |
| `v{n}` | Schema version, an integer of 1 or more. |

The whole name must be lowercase; the validator rejects an uppercase name instead of lowercasing it. Real topics:

```text
onex.evt.omniclaude.session-started.v1
onex.cmd.omninode.routing-requested.v1
onex.cmd.platform.architecture-validate.v1
onex.evt.platform.node-heartbeat.v1
onex.dlq.omnibase-infra.intents.v1
```

### No environment prefix

Topic names carry no environment prefix such as `dev.` or `prod.`. The validator rejects a name whose first segment is `dev`, `staging`, `prod`, `test` or `local`. The `omnibase_infra.topics` package states the reason: environment isolation is enforced through envelope identity and consumer group naming, not through the topic name. Dead-letter topics follow the same rule; `omnibase_infra.event_bus.topic_constants.build_dlq_topic("intents")` returns `onex.dlq.omnibase-infra.intents.v1`.

### Validating a name

The rules live in `omnibase_core.utils.util_topic_suffix` (the regular expression `TOPIC_SUFFIX_PATTERN` and `check_topic_suffix`) and are exposed by `omnibase_core.validation.validator_topic_suffix`:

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

`validate_topic_suffix` returns a result with `is_valid`, `suffix`, `error` and `parsed` (the parts); `parse_topic_suffix` raises `ValueError` on an invalid name. The same module still has `compose_full_topic(env_prefix, suffix)`, which builds an environment-prefixed name; it emits a `DeprecationWarning` and should not be used for new topics.

### Where topic names are declared

A node declares its topics in its contract YAML, under `event_bus.subscribe_topics` and `event_bus.publish_topics`, not as string literals in Python. From `omnibase_infra`'s `nodes/node_architecture_validator/contract.yaml`:

```yaml
event_bus:
  version: {major: 0, minor: 1, patch: 0}
  subscribe_topics:
    - onex.cmd.platform.architecture-validate.v1
  publish_topics:
    - onex.evt.platform.architecture-validated.v1
```

In `omnibase_core`, `validation/validator_hardcoded_topics.py` checks that topic names are not hard-coded in application code. Topics shared across packages are the `TopicBase` enum in `omnibase_core.topics`, whose values are the wire names themselves (many are read from `topic_base_names.yaml` beside it). `build_topic(base)` in the same module checks a name against its own, looser pattern (the event name may have extra dot-separated segments and uppercase letters are accepted) and raises `ModelOnexError` when it does not match. Three `TopicBase` names, for example `onex.snapshot.projection.cost.summary.v1`, have six segments and would fail the five-segment validator above.

Platform topics owned by `omnibase_infra` (registration, introspection, heartbeats and similar) are defined in `omnibase_infra.topics.platform_topic_suffixes`; see the [omnibase_infra topic taxonomy](omnibase-infra-topic-taxonomy.md).

---

## Handler Types

`EnumHandlerType` (`omnibase_core.enums.enum_handler_type`, also exported from `omnibase_core.enums`) classifies a handler by the kind of I/O or external system it works with. In `omnibase_core` it types the `handler_type` field of `ModelRuntimeHandlerConfig` and `ModelHandlerDescriptor`. `omnibase_infra` defines a different enum with the same name (`omnibase_infra.enums.EnumHandlerType`, with the members `INFRA_HANDLER`, `NODE_HANDLER`, `PROJECTION_HANDLER` and `COMPUTE_HANDLER`), so check which package an import comes from.

| Member | Value | Meaning in the source |
|--------|-------|------------------------|
| `EXTENSION` | `extension` | Handlers that work with file extensions |
| `SPECIAL` | `special` | Handlers for special cases |
| `NAMED` | `named` | Handlers identified by specific names |
| `HTTP` | `http` | HTTP/REST API handlers |
| `DATABASE` | `database` | Relational database handlers |
| `KAFKA` | `kafka` | Kafka message queue handlers |
| `FILESYSTEM` | `filesystem` | Local or remote file operations |
| `VAULT` | `vault` | Secret management handlers |
| `VECTOR_STORE` | `vector_store` | Vector database handlers |
| `GRAPH_DATABASE` | `graph_database` | Graph database handlers |
| `REDIS` | `redis` | Redis cache and data structure handlers |
| `EVENT_BUS` | `event_bus` | Event bus publish/subscribe handlers |
| `LOCAL` | `local` | Local echo handler for development and tests only, not for production |

Message handlers that the dispatch engine calls implement `ProtocolMessageHandler` (`omnibase_core.protocols.runtime`). Its properties carry the handler's names: `handler_id` (a unique string such as `"user-event-handler"`, used for registration, tracing and error reports), `category` (an `EnumMessageCategory`: event, command or intent), `message_types` (a set of message type names; an empty set accepts every type in the category) and `node_kind` (an `EnumNodeKind`). For the request-to-response handler shape used by nodes, see [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md).

---

## Event Subscriptions

`ModelEventHandlingSubcontract` (`omnibase_core.models.contracts.subcontracts.model_event_handling_subcontract`) configures which events a node handles. The field description calls the values event types, and the default is `["NODE_INTROSPECTION_REQUEST", "NODE_DISCOVERY_REQUEST"]` (upper snake case); the field description also says wildcard patterns are supported.

```python
from omnibase_core.models.contracts.subcontracts.model_event_handling_subcontract import (
    ModelEventHandlingSubcontract,
)
from omnibase_core.models.primitives.model_semver import ModelSemVer

event_handling = ModelEventHandlingSubcontract(
    version=ModelSemVer(major=1, minor=0, patch=0),
    subscribed_events=["NODE_INTROSPECTION_REQUEST", "NODE_DISCOVERY_REQUEST"],
    event_filters={"node_id": "compute-*", "node_name": "processor*"},
    enable_node_id_filtering=True,
    enable_node_name_filtering=True,
    dead_letter_channel="onex.dlq.omnibase-infra.events.v1",
    dead_letter_max_events=1000,
    dead_letter_overflow_strategy="drop_oldest",
)
```

What the model checks:

- `subscribed_events` must not be empty (raises `ModelOnexError`).
- `dead_letter_channel`, when set, may contain only letters, digits, underscores, dots and hyphens (raises `ModelOnexError`).
- `dead_letter_overflow_strategy` must be `drop_oldest`, `drop_newest` or `block` (raises `ModelOnexError`).
- `dead_letter_max_events` must be between 10 and 10000 (a Pydantic field constraint).

`event_filters` holds `fnmatch` patterns keyed by `node_id` and `node_name`; the `enable_node_id_filtering` and `enable_node_name_filtering` flags turn that filtering on.

---

## Fingerprint Format

A contract fingerprint identifies one exact version of a contract's content:

```text
<semver>:<first N hex characters of SHA-256>
```

for example `1.0.0:8fa1e2b4c9d1`. `compute_contract_fingerprint` in `omnibase_core.contracts.contract_hash_registry` normalizes the contract (defaults filled in, nulls removed, keys in canonical order), hashes it, and returns a `ModelContractFingerprint`. The version comes from the contract's `contract_version` field (`0.0.0` when the contract has none). `str()` of the result gives the `<semver>:<hash_prefix>` form, and `ModelContractFingerprint.from_string()` parses it back.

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

---

## Class Naming

Every class name is PascalCase and every function name is snake_case. `NamingConventionChecker` in `omnibase_core.validation.checker_naming_convention` checks both, and also flags class names containing generic words (`Manager`, `Handler`, `Helper`, `Utility`, `Util`, `Service`, `Controller`, `Processor`, `Worker`). Classes ending in `Error` or `Exception`, and classes in `errors/`, `handlers/` or `services/` directories, are exempt from that word check.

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

---

## File Naming

Python files under `src/omnibase_core/` are expected to start with the prefix of their directory. The map is `DIRECTORY_PREFIX_RULES` in `omnibase_core.validation.checker_naming_convention`; read it there for the full list. The `validate-file-naming-conventions` pre-push hook runs the check through the `node_naming_convention_check_compute` node, in warning mode.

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

A top-level directory that is not in the map has no file-name rule.

Two details matter:

- The rule keys on the first directory after `omnibase_core/`. `models/cli/model_cli.py` follows the `models` rule, not the `cli` rule.
- `__init__.py`, `conftest.py` and `py.typed` are always allowed (`ALLOWED_FILES`), and so is any module whose name starts with `_` (`ALLOWED_FILE_PREFIXES`).

`omnibase_infra` has its own conventions; see [omnibase_infra naming conventions](omnibase-infra-naming-conventions.md).

---

## Related Documentation

- **Pydantic Best Practices**: [onex-pydantic-best-practices.md](../guides/onex-pydantic-best-practices.md)
- **Version Semantics**: [onex-version-semantics.md](onex-version-semantics.md)
- **Error Handling**: [onex-error-handling-best-practices.md](../guides/onex-error-handling-best-practices.md)
- **Contract System**: [onex-contract-system.md](../architecture/onex-contract-system.md)
- **Event-Driven Architecture**: [onex-event-driven-architecture.md](../architecture/onex-event-driven-architecture.md)
- **omnibase_infra Topic Taxonomy**: [omnibase-infra-topic-taxonomy.md](omnibase-infra-topic-taxonomy.md)
