---
type: guide
status: current
date: "2026-09-02"
title: "PluginCompute Unit Tests"
topics: [omnibase-infra, plugin, compute, unit]
refs: []
---

<!-- Migrated from omnibase_infra:tests/unit/plugins/README.md on 2026-09-02. -->

# PluginCompute Unit Tests

Unit tests for the `PluginComputeBase` abstract base class.

## Current Status

**PluginJsonNormalizer removed.** The example `PluginComputeBase` subclass was migration
debt under the canonical architecture and has been deleted. Canonical compute logic belongs
in `NodeCompute` archetypes (contract.yaml + handler) in omnimarket.

`PluginComputeBase` stays in `omnibase_infra` as a legacy base class for plugin-style
registration; it is not for new work. `src/omnibase_infra/plugins/examples/__init__.py` is
now an empty package (`__all__` is empty), and no class in the `omnibase_infra` source
subclasses `PluginComputeBase`. These tests keep the base class's behaviour pinned for as
long as it ships.

## What the base class defines

`src/omnibase_infra/plugins/plugin_compute_base.py`:

```python
@abstractmethod
def execute(
    self, input_data: ModelPluginInputData, context: ModelPluginContext
) -> ModelPluginOutputData:
    """Execute computation. MUST be deterministic."""
```

`validate_input(input_data)` and `validate_output(output)` are optional hooks; both
default to doing nothing. The three models live in `omnibase_infra.plugins.models`. The
class conforms to `ProtocolPluginCompute` (`src/omnibase_infra/protocols/protocol_plugin_compute.py`).

## Test Coverage

`tests/unit/plugins/test_plugin_compute_base.py`:

### Protocol Conformance
- `test_protocol_conformance_with_base_class` — Verify base class conforms to protocol

### Abstract Base Class Behavior
- `test_base_class_is_abstract` — Cannot instantiate base class directly
- `test_execute_method_is_abstract` — Must override execute() method
- `test_validation_hooks_are_optional` — Can use base class without validation hooks

### Validation Hook Execution
- `test_validate_input_called_before_execute` — Hook execution order
- `test_validate_output_called_after_execute` — Hook execution order
- `test_validation_errors_propagate` — Validation exceptions bubble up

### Context Propagation
- `test_context_available_in_execute` — Context parameter in execute()
- `test_context_available_in_validation_hooks` — Context in validation hooks

Protocol conformance is checked by duck typing (the instance has a callable `execute`),
not by `isinstance` against the protocol.

### ONEX Architecture Compliance

`tests/unit/plugins/test_onex_architecture_compliance.py` holds two classes.
`TestOnexArchitectureCompliance` covers what a compute plugin must not do: network, file or
database I/O, global state, output that changes between identical calls, unseeded
randomness, reading the clock instead of a time passed in the context, mutating its input
or context, effect-layer work, multi-source aggregation and workflow coordination. It also
covers what it may do: seeded randomness and a time value provided in the context.
`TestArchitecturalBenefits` shows that plugins are testable, composable and safe to scale
horizontally.

These tests state the rules; they do not detect a violation in your plugin. Every one runs
against plugin classes defined inside the test file, some deliberately violating and some
compliant, and never loads a plugin from the source tree. The network, file and database
tests patch the forbidden call (for example `urllib.request.urlopen`) to raise, and assert
that the error surfaces.

## What is enforced, and where

None of the rules above is checked in code against a plugin. The one rule that is enforced
in code is a different one, synchronous execution. `RegistryCompute`
(`src/omnibase_infra/runtime/registry_compute.py`) checks every plugin at registration in
`_validate_sync_enforcement`: an `async def execute`, or any other public async method,
raises `ComputeRegistryError` ("Compute plugins must be synchronous by default") unless the
plugin is registered with `deterministic_async=True`. `tests/unit/runtime/test_registry_compute.py`
pins this (`test_reject_async_execute_without_flag`, `test_accept_async_with_flag`,
`test_reject_any_async_public_method`, `test_allow_private_async_methods`).

Determinism itself (same input and context, same output) is a contract on the author,
written in the class docstring and in
[Compute Plugin Determinism](../architecture/omnibase-infra-compute-plugin-determinism.md),
which gives the verification tests a plugin author should write.

## Running Tests

From a clone of `omnibase_infra`:

```bash
uv run pytest tests/unit/plugins/ -v
uv run pytest tests/unit/runtime/test_registry_compute.py -v
```

## Dependencies

Tests require:
- `pytest` framework
- `omnibase_infra.plugins.plugin_compute_base` (exists — legacy base class, not for new work)
