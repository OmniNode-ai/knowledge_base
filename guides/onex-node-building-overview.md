---
type: guide
status: current
date: "2026-11-24"
title: "Node Building Guide"
topics:
  - omnibase-core
  - node
  - building
  - overview
refs: []
---

<!-- Migrated from omnibase_core:docs/guides/node-building/README.md on 2026-09-02 -->

# Node Building Guide

**Status**: Active
**Applies to**: omnibase-core 0.47
**Target Audience**: Developers building ONEX nodes
**Prerequisites**: Python 3.12+, `uv`, Basic async/await understanding

## Overview

This comprehensive guide teaches you how to build production-ready nodes for the ONEX framework. Whether you're a human developer or an AI agent, you'll learn the patterns, practices, and principles for creating robust, scalable nodes.

### v0.4.0 Architecture Update

As of v0.4.0, the ONEX node architecture has been streamlined:

- **`NodeReducer`** and **`NodeOrchestrator`** are now the PRIMARY implementations (FSM/workflow-driven)
- The "Declarative" suffix has been removed - these ARE the standard
- Legacy imperative implementations have been **removed** (no deprecation period)

**Import paths**:
```python
# Primary implementations (recommended)
from omnibase_core.nodes import NodeCompute, NodeEffect, NodeReducer, NodeOrchestrator

# Note: Legacy implementations have been removed in v0.4.0
# All nodes must use the FSM/workflow-driven implementations above
```

> **Terminology Reference**: For canonical definitions of ONEX concepts (Event, Intent, Action, Reducer, Orchestrator, Effect, Handler, Projection, Runtime), see the [ONEX Terminology Guide](../reference/onex-terminology-guide.md).

## Fundamental Concept: Nodes Are Thin Shells

Before diving into tutorials, understand this core principle:

**Nodes are coordination shells. Handlers own the business logic.**

A node receives input, delegates to a handler, and returns the handler's output. The node itself should contain no business logic -- it is a thin wrapper that provides lifecycle management, dependency injection, and contract enforcement. All domain logic lives in **handlers**, which are defined and selected by **YAML contracts**.

```
Node (thin shell)
  |
  +-- receives input
  +-- resolves handler from YAML contract
  +-- delegates to handler
  +-- returns handler output
```

For a deep dive into this architecture, see the [Handler Architecture Guide](../architecture/onex-handler-architecture.md).

### Handler Shape

Every handler, whatever the node kind, has the same definition-B shape: one method, `handle(self, request: ModelX) -> ModelY`, a typed request in and a typed response out. The runtime adapter owns the event envelope; a handler imports no envelope type and returns no envelope or output wrapper. `onex new node` scaffolds that shape for all four kinds, and each scaffolded contract declares its archetype and purity:

| Node Kind | `--type` | `descriptor.purity` in the scaffold | Role |
|-----------|----------|-------------------------------------|------|
| **EFFECT** | `effect` | `impure` | Talks to the external world: files, databases, APIs |
| **COMPUTE** | `compute` | `pure` | Pure transformation, no I/O |
| **REDUCER** | `reducer` | `pure` | State aggregation |
| **ORCHESTRATOR** | `orchestrator` | `impure` | Workflow coordination |

The tutorials build a COMPUTE node ([first node](omnibase-core-first-node.md), [COMPUTE tutorial](onex-node-building-03-compute-node-tutorial.md)) and an EFFECT handler ([Handler Authoring Guide](handler-authoring-guide.md)) with `handle(request) -> response`, each executed against `omnibase-core` 0.47.78. The platform's own nodes use the same layout; the public [omnimarket node tree](https://github.com/OmniNode-ai/omnimarket/tree/v0.4.320/src/omnimarket/nodes) holds one `node_<name>_<kind>/` directory per node.

## What You'll Learn

- **Fundamentals**: What nodes are and their role in the ONEX ecosystem
- **Handler Architecture**: How nodes delegate to handlers via YAML contracts
- **Node Types**: When to use EFFECT, COMPUTE, REDUCER, or ORCHESTRATOR
- **Step-by-Step Tutorials**: Build each node type from scratch
- **Patterns Library**: Reusable patterns for common scenarios
- **Testing Strategies**: How to test nodes thoroughly
- **Common Pitfalls**: What to avoid and how to fix issues

## Guide Structure

### 1. Fundamentals

- 01. What is a Node? - Definition, purpose, and role in ONEX
- 02. Node Types - EFFECT, COMPUTE, REDUCER, ORCHESTRATOR explained
- Handler Architecture - How nodes delegate to handlers via YAML contracts

### 2. Step-by-Step Tutorials

Each tutorial takes you from zero to a working, tested node:

- 03. COMPUTE Node Tutorial - Build a data transformation node
- 04. EFFECT Node Tutorial - Build a file backup node
- 05. REDUCER Node Tutorial - Build a data aggregation node
- 06. ORCHESTRATOR Node Tutorial - Build a workflow coordination node

### 3. Advanced Topics

- 07. Patterns Catalog - Common patterns with code
- 08. Common Pitfalls - What to avoid
- 10. Agent Templates - Agent-friendly structured templates

## Quick Start

**Never built a node before?** Start here:

1. Read What is a Node? (5 min)
2. Read Node Types (10 min)
3. Follow the COMPUTE Node Tutorial (30 min)
4. Test your node and celebrate! 🎉

**Built nodes before?** Jump to:

- Patterns Catalog for reusable patterns
- Agent Templates for structured templates

## Development Notes

This guide is designed to be developer-friendly with:

- ✅ **Structured formats**: Clear, parseable patterns
- ✅ **Complete code examples**: Copy-paste ready
- ✅ **Step-by-step instructions**: Actionable numbered steps
- ✅ **Validation checkpoints**: Verify success at each stage
- ✅ **Template library**: Reusable structured templates

See Agent Templates for specialized agent-focused content.

## Prerequisites

Before building nodes, ensure you have:

### Required

- **Python 3.12+**: `python --version`
- **uv**: `uv --version`
- **The ONEX runtime**: `uv pip install omninode-onex` (installs `omnibase_core` and the `onex` command; see [Building on the ONEX runtime](getting-started-local.md))
- **Basic async/await knowledge**: Understanding of Python async patterns

### Recommended

- **Git**: For version control
- **pytest**: For testing (`uv add --group dev pytest`)
- **mypy**: For type checking (`uv add --group dev mypy`)
- **IDE with Python support**: VSCode, PyCharm, or similar

### Verification

Verify your environment:

```bash
# Check Python version
python --version  # Should be 3.12+

# Check uv
uv --version  # Prints the installed uv version

# Install the ONEX runtime (if not already installed)
uv pip install omninode-onex

# Verify installation (v0.4.0+ with primary node implementations)
uv run python -c "from omnibase_core.nodes import NodeCompute, NodeReducer, NodeOrchestrator; print('✓ omnibase_core ready!')"
```

## Learning Path

### Beginner Path (First Time Building Nodes)

1. **Foundations** (30 min)
   - Read: What is a Node?
   - Read: Node Types

2. **First Node** (1-2 hours)
   - Tutorial: COMPUTE Node
   - Practice: Build a simple calculator node

3. **Testing** (30 min)
   - Read: [Testing Guide](omnibase-core-testing.md)
   - Practice: Test your calculator node

4. **Second Node** (1-2 hours)
   - Tutorial: Choose EFFECT or REDUCER based on your needs
   - Practice: Build and test

### Intermediate Path (Some Experience)

1. **Review Patterns** (30 min)
   - Read: Patterns Catalog
   - Identify patterns for your use case

2. **Build Complex Node** (2-4 hours)
   - Tutorial: ORCHESTRATOR Node
   - Practice: Build workflow coordinator

3. **Avoid Pitfalls** (30 min)
   - Read: Common Pitfalls
   - Review your code for anti-patterns

### Advanced Path (Experienced Developer)

1. **Deep Dive**
   - Review: [ONEX Four-Node Architecture](../architecture/onex-four-node-architecture.md)
   - Study: Real implementations in `src/omnibase_core/nodes/`

2. **Custom Patterns**
   - Extend: Base node classes
   - Create: Domain-specific patterns

3. **Contribute**
   - Share: Your patterns back to the community
   - Document: Your discoveries

## Project Integration

### Adding Nodes to Your Project

```
# In your project directory
uv add omninode-onex

# Create node structure
mkdir -p src/your_project/nodes
touch src/your_project/nodes/__init__.py

# Follow tutorials to create nodes
# Example: src/your_project/nodes/node_data_processor_compute.py
```

### Project Structure

```
your_project/
├── pyproject.toml                    # Project configuration
├── src/
│   └── your_project/
│       ├── __init__.py
│       ├── nodes/                    # Your nodes here
│       │   ├── __init__.py
│       │   ├── node_data_processor_compute.py
│       │   ├── node_api_client_effect.py
│       │   ├── node_aggregator_reducer.py      # Uses NodeReducer (FSM-driven)
│       │   └── node_workflow_orchestrator.py   # Uses NodeOrchestrator (workflow-driven)
│       ├── models/                   # Your models
│       └── enums/                    # Your enums
└── tests/
    └── nodes/                        # Node tests
        ├── test_node_data_processor.py
        └── test_node_api_client.py
```

> **Note**: As of v0.4.0, `NodeReducer` and `NodeOrchestrator` are the primary FSM/workflow-driven implementations. Use these for new nodes.

## Getting Help

- **Documentation Issues**: File an issue in the repository
- **Pattern Questions**: Check Patterns Catalog
- **Code Examples**: See `src/omnibase_core/nodes/` for real implementations
- **Testing Help**: See the [Testing Guide](omnibase-core-testing.md)

## Contributing

Found a better pattern? Want to share a tutorial? Contributions welcome!

1. Follow existing structure and formatting
2. Include working code examples
3. Test all code before submitting
4. Update this README if adding new content

## What's Next?

Ready to start building? Choose your path:

- **New to nodes?** → What is a Node?
- **Know the basics?** → COMPUTE Node Tutorial
- **Need patterns?** → Patterns Catalog
- **Ready to test?** → [Testing Guide](omnibase-core-testing.md)

Happy node building! 🚀
