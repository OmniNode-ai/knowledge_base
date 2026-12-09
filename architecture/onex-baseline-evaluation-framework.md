---
type: architecture
status: accepted
date: "2026-09-02"
title: "ONEX Baseline Evaluation Framework"
topics: [evaluation, benchmarking, occ, agents]
refs: []
---

# ONEX Baseline Evaluation Framework

The baseline evaluation framework is a set of building blocks for an A/B comparison: run the same
development tasks once with a group of ONEX feature flags on (treatment) and once with them off
(baseline), then compare the results. The data models live in the public `omnibase_core`
package and the runner and helpers in the public `omnibase_infra` package. The runner and its
helpers are covered by `omnibase_infra`'s unit tests.

## How it works

`ServiceEvalRunner` (`src/omnibase_infra/services/eval/service_eval_runner.py`) is constructed with
a workspace root, the directory that holds the repositories the tasks name:

```python
from omnibase_infra.services.eval.service_eval_runner import ServiceEvalRunner

runner = ServiceEvalRunner(workspace_root="/path/to/workspace")
on_runs, off_runs = runner.run_ab_suite(suite)  # suite is a ModelEvalSuite
```

`run_ab_suite(suite)` runs every task in `onex_on` mode, then every task in `onex_off` mode, and
returns the two lists of `ModelEvalRun`. `run_suite(suite, mode)` and `run_task(task, mode)` run
one mode or one task. For each task run the runner:

1. Records the repository's current commit (`git rev-parse HEAD`, or `unknown`).
2. Sets three flags in its own process environment: `ENABLE_REAL_TIME_EVENTS`,
   `ENABLE_CONSUMER_HEALTH_EMITTER` and `ENABLE_CONSUMER_HEALTH_TRIAGE`, all `true` for `onex_on`
   and all `false` for `onex_off`. The values are saved in the run's `env_snapshot` and the
   previous values are restored when the run ends.
3. Runs each of the task's `setup_commands` as a shell command in the repository, with a 60-second
   limit each. A failing setup ends the run with `success=False`.
4. Runs each of the task's `success_criteria` as a shell command; a criterion passes when it exits
   0 within `max_duration_seconds`.

The runner records two metrics: `latency_ms`, the time spent on setup and criteria, and, when the
task has criteria, `success_rate`, the share of criteria that passed.

Helpers in the same directory, `src/omnibase_infra/services/eval/`, cover the other steps:

- `baseline_passthrough.py` reports whether the same three flags are all off.
- `metric_collector.py` provides `MetricCollector`, which keeps the metric events of one
  correlation id, handed to it with `record_event()`.
- `eval_event_emitter.py` turns a `ModelEvalReport` into the JSON payload of an eval-completed
  event for the topic `onex.evt.omnibase-infra.eval-completed.v1`.
- `eval_regression_check.py` provides `check_eval_regression(report, threshold=0.30)`, which
  reports a regression when the share of tasks where ONEX was worse is above the threshold.

## Related but separate

- `ServiceAutoEvalRunner` (`src/omnibase_infra/services/service_auto_eval_runner.py`) is a
  different feature: it sends evaluation tasks to OpenAI-compatible model endpoints under a budget
  cap.
- omnimarket has its own evaluation nodes, for example `node_model_eval_orchestrator`,
  `node_delegation_eval_orchestrator`, `node_llm_eval_harness` and
  `node_code_eval_trial_orchestrator`.

## Current limits

- omnibase_infra: the runner does not send the task's `prompt` to any agent or model; whatever work
  a task needs must happen in its setup commands.
- omnibase_infra: `eval_event_emitter.py` builds the event bytes; publishing them is the caller's
  job.
- omnibase_infra: `MetricCollector` does not consume from Kafka itself; the caller hands it events.
- omnibase_infra: `baseline_passthrough.py` only checks that `KAFKA_BOOTSTRAP_SERVERS` is set; it
  does not test a connection.
