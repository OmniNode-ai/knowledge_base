---
type: architecture
status: accepted
date: "2026-07-21"
title: "Dead Letter Queue (DLQ) Message Format"
topics: [omnibase-infra, dlq, message, format]
refs: []
---


# Dead Letter Queue (DLQ) Message Format

## Overview

The Dead Letter Queue (DLQ) is a critical component of ONEX's message processing infrastructure. When a message cannot be processed after exhausting all retry attempts, it is published to the DLQ for investigation, auditing, and potential reprocessing.

**Purpose**:
- **Error Isolation**: Prevent poison messages from blocking healthy message processing
- **Auditability**: Preserve complete context of failed messages for debugging
- **Recovery**: Enable manual or automated reprocessing after fixes are applied
- **Observability**: Provide visibility into system failures and error patterns

**Related Documentation**:
- [ONEX error handling best practices](../guides/onex-error-handling-best-practices.md)
- [DLQ replay runbook](../runbooks/omnibase-infra-dlq-replay.md)
- [DLQ quarantine ownership](../reference/omnibase-infra-dlq-quarantine-ownership.md)

---

## DLQ Topic Configuration

The DLQ topic comes from `ModelKafkaEventBusConfig.dead_letter_topic` when set (also `KAFKA_DEAD_LETTER_TOPIC`). When it is unset the bus uses `get_dlq_topic(category)`, which builds `onex.dlq.omnibase-infra.<category>.v1` (category `intents`, `events` or `commands`; domain categories such as `platform` are accepted). Other producers declare their own sinks, for example `onex.dlq.omnimarket.<name>.v1`.

```python
from omnibase_infra.event_bus.models.config import ModelKafkaEventBusConfig

config = ModelKafkaEventBusConfig(
    bootstrap_servers="kafka:9092",
    dead_letter_topic="my-service.dlq",  # Optional; default is None
)
```

---

## DLQ Payload Schema

When a message is published to the DLQ, it contains the original message with comprehensive failure metadata.

### JSON Schema

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "DLQPayload",
  "type": "object",
  "required": [
    "original_topic",
    "original_message",
    "failure_reason",
    "failure_timestamp",
    "correlation_id",
    "retry_count",
    "error_type"
  ],
  "properties": {
    "original_topic": {
      "type": "string",
      "description": "The Kafka topic from which the message originated"
    },
    "original_message": {
      "type": "object",
      "description": "The original message that failed processing",
      "properties": {
        "message_id": {
          "type": "string",
          "description": "ID of the failed message"
        },
        "key": {
          "type": ["string", "null"],
          "description": "Original message key (UTF-8 decoded)"
        },
        "value": {
          "type": "string",
          "description": "Original message value (UTF-8 decoded), with credential-named fields stripped"
        },
        "offset": {
          "type": "integer",
          "description": "Kafka offset of the original message"
        },
        "partition": {
          "type": "integer",
          "description": "Kafka partition of the original message"
        }
      },
      "required": ["value", "offset", "partition"]
    },
    "failure_reason": {
      "type": "string",
      "description": "Human-readable error message describing the failure"
    },
    "failure_timestamp": {
      "type": "string",
      "format": "date-time",
      "description": "ISO-8601 timestamp when the failure occurred"
    },
    "correlation_id": {
      "type": "string",
      "format": "uuid",
      "description": "UUID for distributed tracing correlation"
    },
    "retry_count": {
      "type": "integer",
      "minimum": 0,
      "description": "Number of message-level retry attempts before DLQ"
    },
    "error_type": {
      "type": "string",
      "description": "Python exception class name (e.g., 'ValueError', 'InfraConnectionError')"
    },
    "consumer_group": {
      "type": "string",
      "description": "Consumer group that was processing the message"
    },
    "redacted_fields": {
      "type": "array",
      "items": { "type": "string" },
      "description": "Optional. Names of credential-named fields stripped from original_message.value"
    },
    "failure_class": {
      "type": "string",
      "enum": [
        "publisher_malformed",
        "no_dispatcher",
        "valid_unrouted",
        "consumer_error",
        "projection_wedge_exhausted",
        "dispatch_deadline_exceeded"
      ],
      "description": "Optional. Structured failure classification (EnumDlqFailureClass)"
    },
    "validation_detail": {
      "type": "string",
      "description": "Optional. Detail accompanying the failure class"
    },
    "serialization_fallback": {
      "type": "boolean",
      "description": "Present and true when the payload was not JSON-serializable and a fallback payload was written"
    }
  }
}
```

### Field Descriptions

| Field | Type | Description |
|-------|------|-------------|
| `original_topic` | string | The Kafka topic from which the failed message originated |
| `original_message.message_id` | string | The ID of the failed message |
| `original_message.key` | string \| null | The original message key, UTF-8 decoded. Null if no key was present |
| `original_message.value` | string | The original message body, UTF-8 decoded. Credential-named fields are stripped, so the value is not always byte-for-byte the original |
| `original_message.offset` | integer | The Kafka offset of the original message for replay reference. Comes from the failed message and may be absent |
| `original_message.partition` | integer | The Kafka partition of the original message. Comes from the failed message and may be absent |
| `failure_reason` | string | Human-readable description of why processing failed |
| `failure_timestamp` | string (ISO-8601) | When the failure occurred and message was sent to DLQ (`datetime.isoformat()`, with a `+00:00` offset) |
| `correlation_id` | string (UUID) | Distributed tracing ID to correlate with logs and other events |
| `retry_count` | integer | Number of message-level retry attempts before DLQ routing |
| `error_type` | string | The Python exception class name for categorization |
| `consumer_group` | string | The consumer group that was processing the message |
| `redacted_fields` | array of string | Optional. Names of credential-named fields stripped from `original_message.value` |
| `failure_class` | string (enum) | Optional. One of `publisher_malformed`, `no_dispatcher`, `valid_unrouted`, `consumer_error`, `projection_wedge_exhausted`, `dispatch_deadline_exceeded` (`EnumDlqFailureClass`) |
| `validation_detail` | string | Optional. Detail accompanying `failure_class` |
| `serialization_fallback` | boolean | `true` only on the fallback payload written when the original is not JSON-serializable; the message key is `repr`-encoded and the value is `<non-serializable>` |

---

## DLQ Headers Schema

DLQ messages include both standard ONEX event headers and DLQ-specific headers for routing and filtering.

### Standard Headers (from ModelEventHeaders)

These headers are present on all ONEX event bus messages:

| Header | Type | Description |
|--------|------|-------------|
| `content_type` | string | Always `"application/json"` for DLQ messages |
| `correlation_id` | string (UUID) | Same as payload `correlation_id` |
| `message_id` | string (UUID) | Unique identifier for this DLQ message |
| `timestamp` | string (ISO-8601) | When the DLQ message was created |
| `source` | string | The bus environment string (e.g., `"dev"`) |
| `event_type` | string | `"dlq_message"` for DLQ entries; `"dlq_raw_message"` for records that could not be parsed into a message |
| `schema_version` | string | Schema version (default: `"1.0.0"`) |
| `priority` | string | Message priority level |
| `retry_count` | string | Current retry count (as string) |
| `max_retries` | string | Maximum allowed retries (as string) |

### DLQ-Specific Headers

These additional headers are appended specifically for DLQ messages:

| Header | Type | Description |
|--------|------|-------------|
| `original_topic` | string | The topic where processing failed |
| `failure_reason` | string | Error message describing the failure |
| `failure_timestamp` | string (ISO-8601) | When the failure occurred |
| `dlq_topic` | string | The resolved DLQ topic the record was written to |
| `dlq_topic_fallback_from` | string | Only on the fallback path: the configured sink that could not be written |
| `failure_class` | string | Only when a failure class was supplied (see `failure_class` above) |

If the configured sink cannot be written, the bus retries once against the derived category DLQ topic and adds `dlq_topic_fallback_from`.

**Note**: All header values are UTF-8 encoded bytes in Kafka.

---

## Example DLQ Message

### Payload

```json
{
  "original_topic": "onex.evt.omnimarket.order-created.v1",
  "original_message": {
    "message_id": "3f2b8c1e-5a47-4d2e-9b6a-0c1d2e3f4a5b",
    "key": "order-12345",
    "value": "{\"order_id\": \"12345\", \"customer_id\": \"cust-789\", \"total\": 99.99}",
    "offset": 42,
    "partition": 3
  },
  "failure_reason": "Database connection timeout after 30s",
  "failure_timestamp": "2024-01-15T14:32:17.456789+00:00",
  "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
  "retry_count": 3,
  "error_type": "InfraTimeoutError",
  "consumer_group": "order-service"
}
```

### Headers

```
content_type: application/json
correlation_id: 550e8400-e29b-41d4-a716-446655440000
message_id: 7c9e6679-7425-40de-944b-e07fc1f90ae7
timestamp: 2024-01-15T14:32:17.789012+00:00
source: dev
event_type: dlq_message
schema_version: 1.0.0
priority: normal
retry_count: 0
max_retries: 3
original_topic: onex.evt.omnimarket.order-created.v1
failure_reason: Database connection timeout after 30s
failure_timestamp: 2024-01-15T14:32:17.456789+00:00
dlq_topic: onex.dlq.omnibase-infra.events.v1
```

---

## DLQ Processing Workflow

```
┌─────────────────────────────────────────────────────────────────┐
│                    Message Processing Flow                       │
│                                                                   │
│  ┌─────────┐    ┌──────────┐    ┌─────────┐    ┌────────────┐   │
│  │ Message │───>│ Handler  │───>│ Retry   │───>│ Exhausted? │   │
│  │ Consumed│    │ Attempt  │    │ Policy  │    │            │   │
│  └─────────┘    └──────────┘    └─────────┘    └────────────┘   │
│                       │                              │           │
│                       │ Success                      │ Yes       │
│                       ▼                              ▼           │
│                 ┌──────────┐                   ┌──────────┐     │
│                 │ Commit   │                   │ Publish  │     │
│                 │ Offset   │                   │ to DLQ   │     │
│                 └──────────┘                   └──────────┘     │
│                                                      │           │
│                                                      ▼           │
│                                               ┌──────────┐      │
│                                               │ Commit   │      │
│                                               │ Offset   │      │
│                                               └──────────┘      │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### Conditions for DLQ Routing

A message is routed to the DLQ when:

1. **Retry exhaustion**: `retry_count >= max_retries` (header defaults: 0 and 3)
2. **Handler exception**: The message handler raises an exception
3. **A DLQ topic resolves**: an explicit `dead_letter_topic`, or the default category topic

Two further routes bypass the retry budget: a handler that exceeds the dispatch deadline is quarantined on its first expiry (`failure_class` `dispatch_deadline_exceeded`), and a subscriber that raises `DlqPersistenceUnconfirmedError` causes a rewind (see below).

### Post-DLQ Behavior

- The original message offset is committed only after the DLQ write is confirmed persisted
- If the DLQ write is not confirmed, the partition is rewound and the record is redelivered rather than skipped, so the feed stalls with visible lag until the DLQ is writable
- "Best effort" applies to the publish call, not to offset advancement
- Once the DLQ write is confirmed, processing continues with the next message in the partition

---

## Monitoring and Alerting

### Built-in Metrics and Callbacks

The bus keeps DLQ metrics in `ModelDlqMetrics` (`total_publishes`, `successful_publishes`, `failed_publishes`, `topic_counts`, `error_type_counts`, and latency fields) and delivers `ModelDlqEvent` objects to callbacks registered with `register_dlq_callback`. These are the built-in source for the metrics below.

### Recommended Metrics

| Metric | Type | Description |
|--------|------|-------------|
| `dlq_messages_total` | Counter | Total messages published to DLQ |
| `dlq_messages_by_error_type` | Counter | DLQ messages grouped by `error_type` |
| `dlq_messages_by_topic` | Counter | DLQ messages grouped by `original_topic` |
| `dlq_publish_failures_total` | Counter | Failed attempts to publish to DLQ |

### Alert Thresholds

| Condition | Severity | Recommended Action |
|-----------|----------|-------------------|
| DLQ rate > 1% of throughput | Warning | Investigate error patterns |
| DLQ rate > 5% of throughput | Critical | Immediate investigation required |
| Single error_type spike | Warning | Check specific handler/dependency |
| DLQ publish failures | Critical | Check Kafka connectivity |

### Log Patterns

DLQ events are logged with structured context. The snippets below are illustrative; the exact log messages differ in the source.

```python
# Successful DLQ publish
logger.info(
    f"Published failed message to DLQ: {dlq_topic}",
    extra={
        "original_topic": original_topic,
        "dlq_topic": dlq_topic,
        "correlation_id": str(correlation_id),
        "error_type": error_type,
    },
)

# Failed DLQ publish
logger.exception(
    f"Failed to publish to DLQ topic {dlq_topic}",
    extra={
        "original_topic": original_topic,
        "dlq_topic": dlq_topic,
        "correlation_id": str(correlation_id),
        "dlq_error": str(dlq_error),
    },
)
```

---

## Reprocessing DLQ Messages

### Replay Tooling

Reprocessing is done with the DLQ replay tooling: the contract-native node `node_dlq_replay_effect` (consumer group `onex-dlq-replay`; service `dlq-replay-consumer`) or the operator CLI `scripts/dlq_replay.py` (`list` and `replay` subcommands, `--dry-run`, `--enable-tracking`). Messages that cannot be replayed are quarantined to `onex.dlq.omnibase-infra.quarantine.v1`, never dropped. See the [DLQ replay runbook](../runbooks/omnibase-infra-dlq-replay.md) and [DLQ quarantine ownership](../reference/omnibase-infra-dlq-quarantine-ownership.md).

### Automated Reprocessing (with caution)

For automated reprocessing, ensure:

1. **Root cause is fixed**: The underlying issue must be resolved
2. **Idempotency**: Handlers must handle duplicate processing safely
3. **Rate limiting**: Avoid overwhelming the system with reprocessed messages
4. **Monitoring**: Track reprocessed messages separately from fresh messages

---

## Security Considerations

### Sanitization

DLQ messages follow the ONEX error sanitization guidelines via `sanitize_error_message()`:

**Error Message Sanitization**:
The `failure_reason` field in both the DLQ payload and Kafka headers is automatically sanitized
before publishing. If the error message contains any of the following patterns, the entire
message is replaced with `"{ExceptionType}: [REDACTED - potentially sensitive data]"`:

- Credentials: `password`, `secret`, `token`, `api_key`, `bearer`, `credential` (examples; the list is much wider)
- Connection strings: `postgres://`, `mongodb://`, `mysql://`, `redis://`
- Key material: `-----BEGIN`, `private_key`
- And other sensitive patterns (see `SENSITIVE_PATTERNS` in `utils/util_error_sanitization.py`)

**What IS sanitized in DLQ**:
- `failure_reason` field in payload (sanitized error message)
- `failure_reason` header in Kafka message
- `error_message` field in `ModelDlqEvent` (for callbacks)
- Log entries related to DLQ publishing

**What is NOT sanitized in DLQ**:
- `original_message.value` - The original message payload is preserved for debugging, except for credential-named fields, which are stripped by name and listed in `redacted_fields`. It can still contain other sensitive data, so restrict access to DLQ topics.

**Sanitization Example**:
```json
{
  "failure_reason": "ConnectionError: [REDACTED - potentially sensitive data]",
  "error_type": "ConnectionError"
}
```

### Access Control

- DLQ topics should have restricted access (ACLs)
- Only authorized operators should consume from DLQ
- Consider encryption for sensitive message payloads
- Original message payloads in DLQ retain their original content, apart from the credential-named fields listed in `redacted_fields`

---

## Implementation Reference

The DLQ implementation is located in:

- **DLQ publishing**: `src/omnibase_infra/event_bus/mixin_kafka_dlq.py`
  - `MixinKafkaDlq._publish_to_dlq()` and `_publish_raw_to_dlq()`, mixed into `EventBusKafka` in `src/omnibase_infra/event_bus/event_bus_kafka.py`
- **Error Sanitization**: `src/omnibase_infra/utils/util_error_sanitization.py`
  - `sanitize_error_message()` function
  - `SENSITIVE_PATTERNS` constant
- **ModelEventHeaders**: `src/omnibase_infra/event_bus/models/model_event_headers.py`
- **Configuration**: `src/omnibase_infra/event_bus/models/config/model_kafka_event_bus_config.py`

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.1.0 | 2025-01 | Added error message sanitization for DLQ payloads and headers |
| 1.0.0 | 2024-01 | Initial DLQ message format specification |
