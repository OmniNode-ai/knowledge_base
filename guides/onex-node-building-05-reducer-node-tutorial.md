---
type: guide
status: current
date: "2026-09-02"
title: "REDUCER Node Tutorial: Build a Pure FSM Metrics Aggregator"
topics:
  - omnibase-core
  - node
  - building
  - reducer
  - tutorial
refs: []
summary: "A tutorial on building a Pure FSM Metrics Aggregator REDUCER node, presented in two approaches: the recommended ModelServiceReducer wrapper and the NodeReducer base class. Explains the FSM-driven architecture, pure state transitions, intent execution, and testing. For intermediate readers who have completed the prerequisites."
---

# REDUCER Node Tutorial: Build a Pure FSM Metrics Aggregator

**Prerequisites**: [What is a Node?](onex-node-building-01-what-is-a-node.md), [Node Types](onex-node-building-02-node-types.md), the [COMPUTE Node Tutorial](onex-node-building-03-compute-node-tutorial.md) and the [EFFECT Node Tutorial](onex-node-building-04-effect-node-tutorial.md).

This page explains what a REDUCER node is. The step-by-step build of the metrics aggregator is not on this page yet.

## What a REDUCER node is

A REDUCER folds events into state. Written as a function it is

```text
delta(state, event) -> (new_state, intents[])
```

and it is **pure**: no I/O, no clock, no hidden instance state. The same state and event always give the same new state. When the fold decides that something should happen in the outside world (a log line, a write, a notification), the reducer does not do it. It returns an **intent**, a typed description of the side effect, and an EFFECT node carries it out.

As a node, a reducer has the same handler shape as every other kind: `handle(self, request: ModelX) -> ModelY`. The two arguments and two results of `delta` are composed into one request and one response. omnibase_core's own compliance report reducer (`omnibase_core/nodes/node_compliance_report_reducer/`) does exactly this: its request model holds `state` and `check_result`, and its response model holds the new `state` and the `intents`.

The caller owns the state. The handler receives it in each request and returns the next one; it keeps nothing between calls.

To create a project, scaffold a node, test it and run it, follow [Build Your First Node](omnibase-core-first-node.md). [Pattern 5](onex-node-building-07-patterns-catalog.md#pattern-5-order-state-machine) in the patterns catalog shows a reducer handler that returns an intent.

## Next steps

- [ORCHESTRATOR Node Tutorial](onex-node-building-06-orchestrator-node-tutorial.md): coordinate other nodes.
- [Model Intent Architecture](../architecture/onex-model-intent-architecture.md): how intents travel from reducers to effects.
- [Patterns Catalog](onex-node-building-07-patterns-catalog.md): the reducer pattern next to the other three.
