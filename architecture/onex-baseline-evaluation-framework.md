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
package and the runner and helpers in the public `omnibase_infra` package.

**What a reader can rely on today:** the models, the runner, the baseline check, the metric
collector, the event payload builder and the regression check exist and are covered by
`omnibase_infra`'s unit tests. The public `onex_change_control` repository holds the pieces in
between: `compute_eval_report()` (`src/onex_change_control/eval/comparator.py`) pairs the on and
off runs by task and builds a `ModelEvalReport`, and `SuiteManager` loads and validates a suite
file such as its ten-task `eval_suites/standard_v1.yaml`. Outside tests, nothing in the public
repositories calls the runner or these functions: there is no command, skill, scheduled job or
dashboard that runs an evaluation or shows its results. To use the framework you write that glue
yourself.

## Data models (omnibase_core)

Each model has its own module in `omnibase_core.models.governance`, for example
`omnibase_core.models.governance.model_eval_task`; that package does not re-export them. The enums
are exported from `omnibase_core.enums.governance`.

| Model | What it holds |
|-------|---------------|
| `ModelEvalTask` | One task: `task_id`, `name`, `category`, `prompt`, `repo`, `setup_commands`, `expected_files_changed`, `success_criteria`, `max_duration_seconds`, `tags`, `repeat_count` |
| `ModelEvalSuite` | `suite_id`, `name`, `description`, `tasks`, `created_at`, `version` |
| `ModelEvalRun` | One task run in one mode: `run_id`, `task_id`, `mode`, `started_at`, `completed_at`, `success`, `metrics`, `error_message`, `git_sha`, `env_snapshot` |
| `ModelEvalMetric` | `metric_type`, `value`, `unit` |
| `ModelEvalRunPair` | `task_id`, `onex_on_run`, `onex_off_run`, `delta_metrics`, `verdict` |
| `ModelEvalSummary` | `total_tasks`, `onex_better_count`, `onex_worse_count`, `neutral_count`, `avg_latency_delta_ms`, `avg_token_delta`, `avg_success_rate_on`, `avg_success_rate_off`, `pattern_hit_rate_on` |
| `ModelEvalReport` | `report_id`, `suite_id`, `suite_version`, `generated_at`, `pairs`, `summary` |

| Enum | Values |
|------|--------|
| `EnumEvalMode` | `onex_on`, `onex_off` |
| `EnumEvalMetricType` | `latency_ms`, `token_count`, `success_rate`, `pattern_hit_rate`, `error_count`, `retry_count` |
| `EnumEvalVerdict` | `onex_better`, `onex_worse`, `neutral`, `incomplete` |

## Running tasks (omnibase_infra)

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

1. Resolves `<workspace_root>/<task.repo>` and raises `ValueError` if the resolved path does not
   begin with the workspace root's path.
2. Records the repository's current commit (`git rev-parse HEAD`, or `unknown`).
3. Sets three flags in its own process environment: `ENABLE_REAL_TIME_EVENTS`,
   `ENABLE_CONSUMER_HEALTH_EMITTER` and `ENABLE_CONSUMER_HEALTH_TRIAGE`, all `true` for `onex_on`
   and all `false` for `onex_off`. The values are saved in the run's `env_snapshot` and the
   previous values are restored when the run ends.
4. Runs each of the task's `setup_commands` as a shell command in the repository, with a 60-second
   limit each. A failing setup ends the run with `success=False`.
5. Runs each of the task's `success_criteria` as a shell command; a criterion passes when it exits
   0 within `max_duration_seconds`. The run succeeds when every criterion passes, so a task with no
   criteria succeeds.

The runner records two metrics: `latency_ms`, the time spent on setup and criteria, and, when the
task has criteria, `success_rate`, the share of criteria that passed. It does not send the task's
`prompt` to any agent or model; whatever work a task needs must happen in its setup commands.

## Helpers (omnibase_infra)

All in `src/omnibase_infra/services/eval/`:

- **`baseline_passthrough.py`**: `get_flag_states()`, `is_baseline_mode()` and
  `verify_baseline_passthrough()` report whether the same three flags are all off and whether
  `KAFKA_BOOTSTRAP_SERVERS` is set (a presence check, not a connection test).
- **`metric_collector.py`**: `MetricCollector(correlation_id, window_start=None, topics=None)`
  keeps `ModelMetricEvent` records whose correlation id matches, whose topic is in `topics` (when
  given) and whose timestamp falls inside the collection window, which `stop_collecting()` closes.
  It returns per-metric values, averages and a summary. It does not consume
  from Kafka itself; the caller hands it events with `record_event()`.
- **`eval_event_emitter.py`**: `build_eval_completed_payload(report)` and
  `serialize_eval_event(report)` turn a `ModelEvalReport` into the JSON payload of an
  eval-completed event for the topic `onex.evt.omnibase-infra.eval-completed.v1`. The module builds
  the bytes; publishing them is the caller's job.
- **`eval_regression_check.py`**: `check_eval_regression(report, threshold=0.30)` returns a
  `ModelEvalRegressionResult` with `is_regression` true when the share of tasks where ONEX was
  worse (`summary.onex_worse_count / summary.total_tasks`) is above the threshold. The threshold
  must be between 0.0 and 1.0. An empty report is never a regression.

## Related but separate

- `ServiceAutoEvalRunner` (`src/omnibase_infra/services/service_auto_eval_runner.py`) is a
  different feature: it sends evaluation tasks to OpenAI-compatible model endpoints under a budget
  cap. The declaration of the eval-completed topic in
  `src/omnibase_infra/topics/platform_topic_suffixes.py` describes it as the topic for autonomous
  LLM evaluation results and names `ServiceAutoEvalRunner` as its producer, although that module
  contains no publishing code.
- omnimarket has its own evaluation nodes, for example `node_model_eval_orchestrator`,
  `node_delegation_eval_orchestrator`, `node_llm_eval_harness` and
  `node_code_eval_trial_orchestrator`. Its eval-results view, `node_projection_eval_results`, is
  built from omnimarket topics (context ROI runs, delegation acceptance judgements, code-eval runs
  and traced eval items), not from the eval-completed topic above.
