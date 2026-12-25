---
type: guide
status: current
date: "2026-09-01"
title: "omnibase_spi Protocol Composition Patterns"
topics:
  - omnibase_spi
  - protocols
  - design-patterns
refs: []
---

<!-- Migrated from omnibase_spi:docs/patterns/PROTOCOL-COMPOSITION-PATTERNS.md on 2026-09-01 -->

# Protocol Composition Patterns

## Overview

Advanced protocol design patterns for composing complex behaviors from simpler protocol components.

> **Import paths used below**: `ProtocolLogger`, `ProtocolHealthMonitor` are
> in `omnibase_spi.protocols.core`. `ProtocolPerformanceMetrics` is a
> `types`-domain data protocol (`omnibase_spi.protocols.types`), not a
> `core`-domain protocol — see `CORE.md` (in the omnibase_spi repository) for the
> `ProtocolPerformanceMetricsCollector` (also in `omnibase_spi.protocols.core`)
> that produces it and records metrics. `ProtocolWorkflowEvent` and
> `ProtocolResult` are in `omnibase_spi.protocols.types`;
> `ProtocolWorkflowParameters` is in
> `omnibase_spi.protocols.types.protocol_workflow_orchestration_types`. `ProtocolServiceRegistry`
> is in `omnibase_spi.protocols.container`. `ProtocolWorkflowOrchestrator`,
> `ProtocolWorkflowEventBus`, `ProtocolEventStore` are in
> `omnibase_spi.protocols.workflow_orchestration` — there is no single
> `ProtocolWorkflowPersistence`, see `WORKFLOW-ORCHESTRATION.md` (in the omnibase_spi repository).
> The composite/facade/chain/pipeline class names below (`ProtocolCompositeService`,
> `ProtocolServiceFacade`, `ProtocolProcessingChain`, `ProtocolProcessingPipeline`)
> are illustrative — they are not exported by `omnibase_spi`.

## Composition Patterns

### Protocol Aggregation

Combine multiple protocols into a single interface:

```python
@runtime_checkable
class ProtocolCompositeService(Protocol):
    """Composite service combining multiple protocol capabilities."""

    # Health monitoring capability
    health_monitor: ProtocolHealthMonitor

    # Logging capability
    logger: ProtocolLogger

    # Performance metrics capability
    metrics_collector: ProtocolPerformanceMetricsCollector

    async def perform_operation(self, data: ContextValue) -> ContextValue:
        """Perform operation with full observability."""
        # Use health monitoring
        health_status = await self.health_monitor.get_current_health_status()
        if health_status != "healthy":
            raise ServiceUnavailableError("Service unhealthy")

        # Log operation start
        correlation_id = uuid4()
        await self.logger.emit(
            level="info",
            message=f"Starting operation with data: {data}",
            correlation_id=correlation_id,
        )

        # Record metrics
        start_time = time.time()
        try:
            result = await self._execute_operation(data)
            # Placeholder: build a ProtocolPerformanceMetric for the elapsed time
            timing_metric = make_timing_metric("operation", time.time() - start_time)
            await self.metrics_collector.record_performance_metric(timing_metric)
            return result
        except Exception as e:
            await self.logger.emit(
                level="error",
                message=f"Operation failed: {e}",
                correlation_id=correlation_id,
            )
            raise
```

### Protocol Delegation

Delegate specific responsibilities to specialized protocols:

```python
@runtime_checkable
class ProtocolWorkflowManager(Protocol):
    """Workflow manager with delegated responsibilities."""

    # Delegate workflow orchestration
    orchestrator: ProtocolWorkflowOrchestrator

    # Delegate event handling
    event_bus: ProtocolWorkflowEventBus

    # Delegate persistence (there is no single ProtocolWorkflowPersistence —
    # persistence splits into ProtocolEventStore and ProtocolSnapshotStore)
    event_store: ProtocolEventStore

    async def start_workflow(
        self,
        workflow_type: str,
        instance_id: UUID,
        parameters: ProtocolWorkflowParameters,
        started_event: ProtocolWorkflowEvent,
    ) -> ProtocolResult:
        """Start workflow with full coordination.

        `started_event` is an already-built event; `ProtocolWorkflowEvent` is a
        protocol and is not constructed directly.
        """
        # Delegate to orchestrator
        result = await self.orchestrator.orchestrate_operation(
            operation_type=workflow_type,
            scenario_id=str(instance_id),
            correlation_id=instance_id,
            parameters=parameters,
        )

        # Delegate event publishing
        await self.event_bus.publish_workflow_event(started_event)

        # Delegate persistence: append the "started" event to the event store
        await self.event_store.append_events(
            events=[started_event],
            expected_sequence=None,
            transaction=None,
        )

        return result
```

### Protocol Facade

Provide simplified interface to complex protocol subsystems:

```python
@runtime_checkable
class ProtocolServiceFacade(Protocol):
    """Facade for complex service operations."""

    # Internal protocols
    service_registry: ProtocolServiceRegistry
    health_monitor: ProtocolHealthMonitor
    metrics_collector: ProtocolPerformanceMetricsCollector
    logger: ProtocolLogger

    async def execute_service_operation(
        self,
        service_type: Type[T],
        operation: str,
        parameters: dict[str, ContextValue]
    ) -> ContextValue:
        """Execute service operation with full observability."""
        # Get service
        service = await self.service_registry.resolve_service(service_type)

        # Check health
        health = await self.health_monitor.get_current_health_status()
        if health != "healthy":
            raise ServiceUnavailableError("Service unhealthy")

        # Execute with monitoring
        correlation_id = uuid4()
        start_time = time.time()
        try:
            result = await getattr(service, operation)(**parameters)
            # Placeholder: build a ProtocolPerformanceMetric for the elapsed time
            timing_metric = make_timing_metric(
                f"{service_type.__name__}.{operation}", time.time() - start_time
            )
            await self.metrics_collector.record_performance_metric(timing_metric)
            await self.logger.emit(
                level="info",
                message=f"Operation {operation} completed successfully",
                correlation_id=correlation_id,
            )
            return result
        except Exception as e:
            await self.logger.emit(
                level="error",
                message=f"Operation {operation} failed: {e}",
                correlation_id=correlation_id,
            )
            raise
```

## Advanced Patterns

### Protocol Chain

Chain protocols for sequential processing:

```python
@runtime_checkable
class ProtocolProcessingChain(Protocol):
    """Chain of processing protocols."""

    processors: list[ProtocolDataProcessor]

    async def process_data(
        self,
        data: ContextValue,
        context: dict[str, ContextValue]
    ) -> ContextValue:
        """Process data through chain of processors."""
        current_data = data

        for processor in self.processors:
            # Validate processor health
            if hasattr(processor, 'health_monitor'):
                health = await processor.health_monitor.get_current_health_status()
                if health != "healthy":
                    raise ProcessingError(f"Processor {processor.__class__.__name__} unhealthy")

            # Process data
            current_data = await processor.process(current_data, context)

        return current_data
```

### Protocol Pipeline

Pipeline protocols for parallel processing:

```python
@runtime_checkable
class ProtocolProcessingPipeline(Protocol):
    """Pipeline of parallel processing protocols."""

    processors: dict[str, ProtocolDataProcessor]

    async def process_data_parallel(
        self,
        data: ContextValue,
        context: dict[str, ContextValue]
    ) -> dict[str, ContextValue]:
        """Process data through parallel pipeline."""
        # Execute all processors in parallel
        tasks = []
        for name, processor in self.processors.items():
            task = asyncio.create_task(
                processor.process(data, context),
                name=name
            )
            tasks.append((name, task))

        # Collect results
        results = {}
        for name, task in tasks:
            try:
                results[name] = await task
            except Exception as e:
                results[name] = ProcessingError(f"Processor {name} failed: {e}")

        return results
```

## Best Practices

### Protocol Design

- **Single Responsibility**: Each protocol should have a clear, focused purpose
- **Composition over Inheritance**: Prefer composition for complex behaviors
- **Interface Segregation**: Keep interfaces focused and cohesive
- **Dependency Inversion**: Depend on abstractions, not concretions

### Performance Considerations

- **Async/Await**: Use async patterns for I/O operations
- **Connection Pooling**: Reuse connections where possible
- **Caching**: Cache frequently accessed data
- **Monitoring**: Include performance monitoring in compositions

### Error Handling

- **Specific Exceptions**: Define specific exception types
- **Error Context**: Include context information in errors
- **Recovery Strategies**: Implement appropriate recovery mechanisms
- **Logging**: Log errors with appropriate detail levels

## API Reference

- **`Container Protocols` (in the omnibase_spi repository)** - Dependency injection patterns
- **`Workflow Orchestration` (in the omnibase_spi repository)** - Event-driven FSM
- **`MCP Integration` (in the omnibase_spi repository)** - Multi-subsystem coordination
- **`Event Bus` (in the omnibase_spi repository)** - Distributed messaging

---

*For detailed protocol documentation, see the `API Reference` (in the omnibase_spi repository).*
