---
type: reference
status: current
date: "2026-09-02"
title: "Manifest Models"
topics:
  - omnibase-core
  - manifest
  - models
refs: []
---

<!-- Migrated from omnibase_core:docs/reference/MANIFEST_MODELS.md on 2026-09-02 -->

# Manifest Models

ONEX provides **structured manifest models** for validating and working with system-wide configuration files.

## Overview

Manifest models enable programmatic validation, manipulation, and querying of YAML configuration files that define system behavior. These models leverage Pydantic for schema validation and provide rich APIs for working with complex configurations.

## Available Manifests

### ModelMixinMetadata

**Purpose**: Load, validate, and query mixin metadata from `mixin_metadata.yaml`

**Location**: `src/omnibase_core/models/core/model_mixin_metadata.py`

**Features**:
- Nested Pydantic models for complete mixin metadata
- Version management with semantic versioning
- Configuration schema validation
- Code pattern definitions for generation
- Performance characteristics tracking
- Compatibility validation between mixins

**Usage Example**:
```python
from pathlib import Path
from omnibase_core.models.core.model_mixin_metadata_collection import ModelMixinMetadataCollection

# Load all mixin metadata
# NOTE: from_yaml() is the canonical API for loading YAML manifests
# This is NOT a breaking change - it's the standard Pydantic/ONEX pattern
collection = ModelMixinMetadataCollection.from_yaml(
    Path("src/omnibase_core/mixins/mixin_metadata.yaml")
)

# Get specific mixin
# get_mixin accepts the YAML key ("mixin_retry") or the class name ("MixinRetry")
# and returns None when nothing matches
retry_mixin = collection.get_mixin("mixin_retry")
print(f"Version: {retry_mixin.version}")
print(f"Category: {retry_mixin.category}")

# Check compatibility
mixins_to_use = ["mixin_retry", "mixin_circuit_breaker", "mixin_caching"]
is_compatible, conflicts = collection.validate_compatibility(mixins_to_use)

# Get all mixins by category
flow_control_mixins = collection.get_mixins_by_category("flow_control")
```

**Model Structure**:

The mixin metadata system is made of these models:

1. **ModelMixinMetadata**: Root model for a single mixin
2. **ModelMixinMetadataCollection**: Container for all mixins with query capabilities
3. **ModelMixinCodePatterns**: Code generation patterns and templates
4. **ModelMixinConfigField**: Configuration field definitions
5. **ModelMixinPerformance**: Performance characteristics
6. **ModelMixinPreset**: Preset configurations
7. **ModelMixinVersion**: Version tracking with semantic versioning

**Key Methods**:

| Method | Purpose | Returns |
|--------|---------|---------|
| `from_yaml(path)` | Load metadata from YAML file | `ModelMixinMetadataCollection` |
| `get_mixin(name)` | Retrieve specific mixin metadata by YAML key or class name | `ModelMixinMetadata \| None` |
| `get_mixins_by_category(category)` | Filter by category | `list[ModelMixinMetadata]` |
| `validate_compatibility(mixins)` | Check mixin compatibility | `tuple[bool, list[str]]` |
| `get_all_categories()` | List all categories | `list[str]` |
| `get_mixin_count()` | Count the mixins | `int` |

### ModelDockerComposeManifest

**Purpose**: Validate and manipulate complete `docker-compose.yaml` files

**Location**: `src/omnibase_core/models/docker/model_docker_compose_manifest.py`

**Features**:
- Integrates existing Docker models into unified structure
- Service, network, volume, config, and secret definitions
- Dependency validation (circular dependency detection)
- Port conflict detection
- Load from/save to YAML with full validation

**Usage Example**:
```python
from pathlib import Path
from omnibase_core.models.docker.model_docker_compose_manifest import (
    ModelDockerComposeManifest
)

# Load from YAML
manifest = ModelDockerComposeManifest.from_yaml(
    Path("docker-compose.yaml")
)

# Access services
api_service = manifest.get_service("api")
print(f"Image: {api_service.image}")
print(f"Ports: {api_service.ports}")

# Validate dependencies
dep_warnings = manifest.validate_dependencies()
if dep_warnings:
    print("Dependency issues:", dep_warnings)

# Detect port conflicts
port_warnings = manifest.detect_port_conflicts()
if port_warnings:
    print("Port conflicts:", port_warnings)

# Save to YAML
manifest.save_to_yaml(Path("output.yaml"))
```

**Model Structure**:

The `ModelDockerComposeManifest` integrates these Docker models:

1. **ModelDockerService**: Service definitions with image, command, environment
2. **ModelDockerNetworkConfig**: Network configurations
3. **ModelDockerVolumeConfig**: Volume definitions and mount points
4. **ModelDockerConfigFile**: Configuration file management
5. **ModelDockerSecretFile**: Secret management

A service in turn uses further models from `omnibase_core.models.docker`, such as `ModelDockerBuildConfig`, `ModelDockerDeployConfig`, `ModelDockerHealthcheckConfig`, `ModelDockerRestartPolicy` and `ModelDockerResourceLimits`.

**Key Methods**:

| Method | Purpose | Returns |
|--------|---------|---------|
| `from_yaml(path)` | Load from docker-compose.yaml | `ModelDockerComposeManifest` |
| `save_to_yaml(path)` | Save to docker-compose.yaml | `None` |
| `get_service(name)` | Retrieve service by name (raises `ModelOnexError` if absent) | `ModelDockerService` |
| `validate_dependencies()` | Check for circular dependencies | `list[str]` (warnings) |
| `detect_port_conflicts()` | Find port binding conflicts | `list[str]` (warnings) |
| `get_all_services()` | List all service definitions | `list[ModelDockerService]` |

## Common Patterns

### Pattern 1: Validation Before Deployment

```python
from pathlib import Path
from omnibase_core.models.docker.model_docker_compose_manifest import (
    ModelDockerComposeManifest
)

# Load manifest
manifest = ModelDockerComposeManifest.from_yaml(
    Path("docker-compose.yaml")
)

# Run all validations
dep_issues = manifest.validate_dependencies()
port_issues = manifest.detect_port_conflicts()

if dep_issues or port_issues:
    print("⚠️  Validation failed:")
    for issue in dep_issues:
        print(f"  - Dependency: {issue}")
    for issue in port_issues:
        print(f"  - Port: {issue}")
    exit(1)

print("✅ Validation passed - safe to deploy")
```

### Pattern 2: Dynamic Service Configuration

```python
from omnibase_core.models.docker.model_docker_compose_manifest import (
    ModelDockerComposeManifest
)
from omnibase_core.models.docker.model_docker_service import ModelDockerService
from omnibase_core.models.primitives.model_semver import ModelSemVer

# Load existing manifest
manifest = ModelDockerComposeManifest.from_yaml(
    Path("docker-compose.yaml")
)

# Add new service programmatically (services is a dict keyed by service name)
new_service = ModelDockerService(
    version=ModelSemVer(major=1, minor=0, patch=0),
    name="web-server",
    image="nginx:latest",
    ports=["8080:80"],
    environment={"ENV": "production"}
)

manifest.services["web-server"] = new_service

# Save updated manifest
manifest.save_to_yaml(Path("docker-compose.yaml"))
```

### Pattern 3: Mixin Discovery and Selection

```python
from pathlib import Path
from omnibase_core.models.core.model_mixin_metadata_collection import (
    ModelMixinMetadataCollection
)

# Load all available mixins
collection = ModelMixinMetadataCollection.from_yaml(
    Path("src/omnibase_core/mixins/mixin_metadata.yaml")
)

# Find mixins for specific use case
desired_capabilities = ["mixin_retry", "mixin_caching", "mixin_metrics"]

# Validate compatibility
is_compatible, conflicts = collection.validate_compatibility(
    desired_capabilities
)

if not is_compatible:
    print(f"⚠️  Conflicts detected: {conflicts}")
    # Resolve conflicts or choose alternatives
else:
    print(f"✅ Mixins compatible: {desired_capabilities}")

    # For dependency resolution use MixinDiscovery.get_mixin_dependencies
```

## Integration with ONEX Workflow

### Workflow Step 1: Load Configuration

```python
from pathlib import Path
from omnibase_core.models.docker.model_docker_compose_manifest import (
    ModelDockerComposeManifest
)

# Load during initialization
class NodeDockerOrchestrator(NodeOrchestrator):
    def __init__(self, container: ModelONEXContainer):
        super().__init__(container)

        # Load and validate manifest
        self.manifest = ModelDockerComposeManifest.from_yaml(
            Path(container.get_config("docker_compose_path"))
        )

        # Run validations
        self.validate_manifest()

    def validate_manifest(self) -> None:
        """Run all manifest validations."""
        issues = []
        issues.extend(self.manifest.validate_dependencies())
        issues.extend(self.manifest.detect_port_conflicts())

        if issues:
            raise ModelOnexError(
                message="Docker manifest validation failed",
                error_code=EnumCoreErrorCode.VALIDATION_ERROR,
                context={"issues": issues}
            )
```

### Workflow Step 2: Dynamic Reconfiguration

```python
async def execute_orchestration(
    self,
    input_data: ModelOrchestratorInput
) -> ModelOrchestratorOutput:
    """Reconfigure services based on runtime conditions."""

    # Get current service
    service = self.manifest.get_service("api")

    # Scale based on load
    current_replicas = service.deploy.replicas if service.deploy else 1
    new_replicas = self.calculate_required_replicas(input_data)

    if new_replicas != current_replicas:
        # Update service
        service.deploy.replicas = new_replicas

        # Save updated manifest
        self.manifest.save_to_yaml(
            Path(self.container.get_config("docker_compose_path"))
        )

        # Trigger deployment
        await self.redeploy_service("api")

    return ModelOrchestratorOutput(success=True)
```

## Testing

All manifest models have comprehensive test coverage:

- **Mixin Metadata Tests**: ../../tests/unit/models/core/test_model_mixin_metadata.py - 39 tests
- **Docker Compose Manifest Tests**: ../../tests/unit/models/docker/test_model_docker_compose_manifest.py - 29 tests

**Example Test Pattern**:
```python
import pytest
from pathlib import Path
from omnibase_core.models.docker.model_docker_compose_manifest import (
    ModelDockerComposeManifest
)

def test_load_and_validate_manifest():
    """Test loading and validating a docker-compose.yaml file."""
    # Load test fixture
    manifest = ModelDockerComposeManifest.from_yaml(
        Path("tests/fixtures/docker-compose.yaml")
    )

    # Validate structure
    assert (manifest.version.major, manifest.version.minor) == (3, 8)
    assert len(manifest.services) > 0

    # Validate dependencies
    dep_warnings = manifest.validate_dependencies()
    assert len(dep_warnings) == 0  # No circular dependencies

    # Validate ports
    port_warnings = manifest.detect_port_conflicts()
    assert len(port_warnings) == 0  # No port conflicts
```

## Related Documentation

- [Mixin System Architecture](../architecture/onex-mixin-architecture.md) - Complete mixin system documentation
- [Validation Framework](omnibase-core-validation-framework.md) - Validation framework reference

## Best Practices

### 1. Always Validate on Load

```python
# ✅ Good: Validate immediately after loading
manifest = ModelDockerComposeManifest.from_yaml(path)
if warnings := manifest.validate_dependencies():
    logger.warning(f"Validation warnings: {warnings}")

# ❌ Bad: Skip validation
manifest = ModelDockerComposeManifest.from_yaml(path)
# ... use manifest without validation
```

### 2. Use Type-Safe Access

```python
# ✅ Good: Type-safe access with error handling
try:
    service = manifest.get_service("api")
    port = service.ports[0] if service.ports else None
except ModelOnexError:
    logger.error("Service 'api' not found")

# ❌ Bad: Unsafe dictionary access
service = manifest.services["api"]  # May raise KeyError
port = service.ports[0]  # May raise IndexError
```

### 3. Handle YAML Serialization Carefully

```python
# ✅ Good: Use built-in save methods
manifest.save_to_yaml(Path("docker-compose.yaml"))

# ❌ Bad: Manual YAML serialization
with open("docker-compose.yaml", "w") as f:
    yaml.dump(manifest.model_dump(), f)  # Loses validation and formatting
```

### 4. Version Control Configuration Files

```python
# ✅ Good: Track changes to generated manifests
manifest.save_to_yaml(Path("docker-compose.yaml"))
subprocess.run(["git", "add", "docker-compose.yaml"])
subprocess.run(["git", "commit", "-m", "Update service configuration"])

# ❌ Bad: Overwrite without tracking
manifest.save_to_yaml(Path("docker-compose.yaml"))
# ... no version control
```

## Troubleshooting

### Common Issues

**Issue**: `ValidationError` when loading YAML
```python
# Solution: Check YAML syntax and schema compatibility
try:
    manifest = ModelDockerComposeManifest.from_yaml(path)
except ValidationError as e:
    print(f"Validation errors: {e.errors()}")
    # Fix YAML structure based on error messages
```

**Issue**: Circular dependency detected
```python
# Solution: Review service dependencies
warnings = manifest.validate_dependencies()
for warning in warnings:
    print(f"Circular dependency: {warning}")
# Refactor service dependencies to remove cycles
```

**Issue**: Port conflicts between services
```python
# Solution: Review port mappings
conflicts = manifest.detect_port_conflicts()
for conflict in conflicts:
    print(f"Port conflict: {conflict}")
# Update port mappings to resolve conflicts
```

## Future Enhancements

Planned improvements for manifest models:

1. **Schema Versioning**: Support multiple docker-compose schema versions
2. **Merge Strategies**: Intelligent merging of multiple manifest files
3. **Templating**: Jinja2-based templating for dynamic configuration
4. **Validation Plugins**: Extensible validation framework for custom rules
5. **Import/Export**: Support for other formats (Kubernetes, Nomad, etc.)

---

**See Also**:
- [Mixin System Architecture](../architecture/onex-mixin-architecture.md)
- [Validation Framework](omnibase-core-validation-framework.md)
