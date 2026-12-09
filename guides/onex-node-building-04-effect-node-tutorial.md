---
type: guide
status: current
date: "2026-09-02"
title: "EFFECT Node Tutorial: Build a File Backup System"
topics:
  - omnibase-core
  - node
  - building
  - effect
  - tutorial
refs: []
summary: "A tutorial for building a File Backup Node that performs atomic file operations with transaction support, retry logic, circuit breaker patterns, and rollback handling. Offers the recommended ModelServiceEffect wrapper or the NodeEffect base class, plus testing and troubleshooting. For intermediate developers following the node tutorials."
---

# EFFECT Node Tutorial: Build a File Backup System

**Prerequisites**: [What is a Node?](onex-node-building-01-what-is-a-node.md), [Node Types](onex-node-building-02-node-types.md), and the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md).

This page explains what an EFFECT node is and the handler shape it uses. The step-by-step build of the file backup node is not on this page yet.

## What an EFFECT node is

An EFFECT node is where I/O happens in an ONEX system: files, databases, HTTP calls, message brokers. COMPUTE and REDUCER nodes are pure; when they need something written or fetched, an EFFECT node does it. See [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md) for how the four node kinds hand work to each other.

Like every node, an EFFECT node is a directory holding a `contract.yaml`, a `handlers/` package and a `models/` package. The contract names the handler class and the two models. The node class holds no logic.

The handler has the canonical shape used by every node kind:

```python
class HandlerSomething:
    def handle(self, request: ModelSomethingInput) -> ModelSomethingOutput:
        ...
```

What makes it an EFFECT handler is that it does I/O, and that the contract says so (`descriptor.purity: impure`). Two rules follow from doing I/O:

- **Dependencies come in through the constructor.** A location, a client or a store is a constructor argument, so a test passes its own and the runtime passes the real one.
- **Failures are raised as `ModelOnexError`** with an `EnumCoreErrorCode`, with the original exception chained by `from`.

The [Handler Authoring Guide](handler-authoring-guide.md) covers the handler shape in full. To create a project, scaffold a node, test it and run it, follow [Build Your First Node](omnibase-core-first-node.md).

## Next steps

- [REDUCER Node Tutorial](onex-node-building-05-reducer-node-tutorial.md): fold events into state without I/O, and describe side effects as intents for an EFFECT node to carry out.
- [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md): coordinate several nodes.
- [Patterns Catalog](onex-node-building-07-patterns-catalog.md): EFFECT handlers for storage behind a protocol and for an external API call.
- [Node Class Hierarchy](../architecture/onex-node-class-hierarchy.md): the base classes in `omnibase_core.nodes`.
