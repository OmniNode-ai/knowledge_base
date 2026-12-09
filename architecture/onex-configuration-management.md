---
type: architecture
status: accepted
date: "2026-09-02"
title: "Environment-Based Configuration Management"
topics:
  - omnibase-core
  - configuration
  - management
refs: []
---

# Environment-Based Configuration Management

This page describes four configuration patterns used in the public `omnibase_infra` and
`omnibase_core` packages: a settings class per service, bounded parsing of one variable, a
`from_env()` constructor with a variable prefix, and defaults packaged as YAML.

## Settings class per service

The retry worker's settings class in `omnibase_infra`, from
`src/omnibase_infra/services/retry_worker/config_retry_worker.py`, shows the shape:

```python
class ConfigRetryWorker(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OMNIBASE_INFRA_RETRY_WORKER_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    postgres_dsn: str = Field(
        description=(
            "PostgreSQL connection string. Set via "
            "OMNIBASE_INFRA_RETRY_WORKER_POSTGRES_DSN env var."
        ),
    )

    poll_interval_seconds: int = Field(
        default=30,
        ge=5,
        le=3600,
        ...
    )
```

How this behaves follows from `pydantic-settings`:

- Each field reads the variable `<prefix><FIELD_NAME>`, here
  `OMNIBASE_INFRA_RETRY_WORKER_POLL_INTERVAL_SECONDS`. Names are matched without regard to case.
- Values come from the process environment, then from a `.env` file in the working directory.
  Arguments passed to the constructor take precedence over both.
- A field with no default, such as `postgres_dsn`, must be set, or construction fails.
- Bounds declared with `ge` and `le` are enforced: an out-of-range value fails validation. It is
  not replaced by the default.
- Unknown variables under the prefix are ignored (`extra="ignore"`).

Other prefixes in use include `OMNIBASE_INFRA_CONSUMER_HEALTH_`, `OMNIBASE_INFRA_LLM_COST_`,
`OMNIBASE_INFRA_SESSION_CONSUMER_` and `POST_MERGE_`. Defaults in a settings class are a choice of
each service. When a value is a credential, such as a database DSN, leave it without a default so
that a missing value fails at startup.

## Bounded parsing of one variable

Handlers that read a single numeric setting use `parse_env_int` and `parse_env_float` from
`omnibase_infra.utils` (`src/omnibase_infra/utils/util_env_parsing.py`):

```python
def parse_env_int(
    env_var: str,
    default: int,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
    transport_type: EnumInfraTransportType,
    service_name: str = "unknown",
) -> int:
```

`parse_env_float` has the same parameters with `float` values. The rules are:

1. Variable unset: the function returns `default`.
2. Value cannot be parsed as the type: it raises `ProtocolConfigurationError`, carrying the variable
   name and the transport type; the value itself is redacted.
3. Value below `min_value` or above `max_value`: it logs a warning and returns `default`.
4. Value in range: it returns the parsed value.

The reasoning is recorded in
[ADR: Soft Validation for Environment Variable Parsing](../reference/omnibase-infra-adr-soft-validation-env-parsing.md).
Note the difference from a settings class, where an out-of-range value is an error.

## `from_env()` with a prefix

A configuration object that several services build, each with its own values, takes a prefix. The
circuit breaker configuration in
`src/omnibase_infra/models/resilience/model_circuit_breaker_config.py` is the main example:

```python
config = ModelCircuitBreakerConfig.from_env(
    service_name="kafka.production",
    transport_type=EnumInfraTransportType.KAFKA,
    prefix="KAFKA_CB",
)
```

With the default prefix `ONEX_CB` it reads `ONEX_CB_THRESHOLD` (an integer from 1 to 1000, default
5) and `ONEX_CB_RESET_TIMEOUT` (seconds from 0 to 3600, default 60.0); with `prefix="KAFKA_CB"` it
reads `KAFKA_CB_THRESHOLD` and `KAFKA_CB_RESET_TIMEOUT`. Both go through `parse_env_int` and
`parse_env_float`, so the rules above apply. `service_name` and `transport_type` are not read from
the environment; the caller supplies them.

## Defaults packaged as YAML

Some defaults are not deployment settings at all. In `omnibase_core`, the retry, backoff, circuit
breaker, throttling and connection pool timings that the resilience models fall back to are kept
in a YAML file shipped inside the package,
`src/omnibase_core/models/configuration/resilience_defaults.yaml`, rather than written into code.
`ModelResilienceDefaults.load()` (`model_resilience_defaults.py` beside it) reads and validates the
file once and caches the result.

## Current limits

- omnibase_infra: an out-of-range value is handled differently by pattern: `parse_env_int` and
  `parse_env_float` log a warning and use the default, while a settings class fails validation.
- omnibase_core: no environment variable overrides the packaged resilience defaults; a change is a
  change to the file and a new release of `omnibase_core`.
