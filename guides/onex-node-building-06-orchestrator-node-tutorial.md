---
type: guide
status: current
date: "2026-09-02"
title: "ORCHESTRATOR Node Tutorial: Build a Data Processing Pipeline"
topics:
  - omnibase-core
  - node
  - building
  - orchestrator
  - tutorial
refs: []
summary: "A tutorial for building a Data Processing Pipeline Orchestrator that coordinates COMPUTE, EFFECT, and REDUCER nodes in workflows. Covers the rule that ORCHESTRATOR nodes emit events and intents but cannot return typed results, plus branching, execution modes, error handling, and testing. Aimed at advanced readers who have finished the other node tutorials."
---

# ORCHESTRATOR Node Tutorial: Build a Data Processing Pipeline

**Prerequisites**: the [COMPUTE](onex-node-building-03-compute-node-tutorial.md), [EFFECT](onex-node-building-04-effect-node-tutorial.md) and [REDUCER](onex-node-building-05-reducer-node-tutorial.md) node tutorials.

This page explains what an ORCHESTRATOR node is. The step-by-step build of an orchestrator is not on this page yet.

## What an ORCHESTRATOR node is

An ORCHESTRATOR coordinates other nodes. It decides what work has to happen and in what order, and hands that work on; it does not do the work itself. Copying files belongs to an EFFECT node, arithmetic to a COMPUTE node, folding results into state to a REDUCER. An orchestrator that starts doing any of those has grown business logic it should not hold. See [ONEX Four-Node Architecture](../architecture/onex-four-node-architecture.md) and [Canonical Execution Shapes](../architecture/onex-canonical-execution-shapes.md) for how the four kinds fit together.

As a node, an orchestrator has the same handler shape as every other kind, `handle(self, request: ModelX) -> ModelY`. omnibase_core's own compliance orchestrator (`omnibase_core/nodes/node_compliance_orchestrator/`) is a small real example: its handler walks a directory for `contract.yaml` files and returns one check request per file.

To create a project, scaffold a node, test it and run it, follow [Build Your First Node](omnibase-core-first-node.md). [Pattern 6](onex-node-building-07-patterns-catalog.md#pattern-6-fan-out) in the patterns catalog describes the orchestrator's fan-out.

## Next steps

- [Patterns Catalog](onex-node-building-07-patterns-catalog.md): the patterns side by side.
- [Common Pitfalls](onex-node-building-08-common-pitfalls.md): what goes wrong most often.
- [Node Types](onex-node-building-02-node-types.md): when to choose which kind.
