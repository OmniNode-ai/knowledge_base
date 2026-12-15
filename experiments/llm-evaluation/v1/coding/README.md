# Twelve paired coding cases

On the same six Python tasks and two local Qwen variants, sending a selected review note used **8,362 fewer input tokens (40.1%)** than sending full synthetic event records. Both methods passed the same 11 cases. Output increased by 144 tokens. Each method ran once per task and variant. These observations cannot establish equivalent performance on new tasks or a monetary saving.

| Method | Cases passed | Input tokens | Output tokens |
|---|---:|---:|---:|
| F · Full records | 11/12 | 20,830 | 2,226 |
| G · Selected review note | 11/12 | 12,468 | 2,370 |

## How to check

Open [assignments.csv](assignments.csv) or run [check_coding.py](check_coding.py) from this directory with Python 3.12 or newer. The checker uses only the standard library. It makes no model requests and executes no submitted code.

```sh
uv run --offline --no-project --no-cache python -I -B check_coding.py
```

1. Select F and G. The application picked the note for G before calling the model. Pair by task and variant, keeping the same lane within each pair. All 24 assignments returned results.
2. Count a pass only if every check passed and the first failure field is blank. The recorded evaluator checked exact results and that inputs were unchanged. Both methods failed R2 on variant B with 17 of 45 checks passed. The first failure was at index 3, the fourth check.
3. Sum input and output separately for each method. Divide the input difference by 20,830. The percentage compares sums over the same 12 pairs.
4. To compare all four methods, include C (a fixed review with an example) and D (ordered events). Assignment `main-C1-A-1-C` timed out. Its score and tokens are unknown. Removing C1/A from **every** method leaves 11 cases. C and D each passed 11/11. F and G each passed 10/11. This is an overlapping subset of the first comparison.

## What the rows mean

This file contains all 48 assignments in the four selected methods for phase `main`, repetition 1. It is a projection of the sanitized coding export. The 24 control assignments allow the four-method comparison. No follow-up attempts enter these results.

- `assignment_id` joins the exported phase, task, variant, repetition and method (`arm`) with hyphens. For example, `main-R2-B-1-G` names the selected-note assignment for the second state-update task on variant B. IDs are study labels. The task prefixes C, O and R stand for computation, orchestration and state update.
- `variant` A or B identifies the model variant. `lane` 1 or 2 is an anonymous placement label within each variant. `delivery` distinguishes completed assignments from the timeout.
- `input_tokens`, `output_tokens` and `total_tokens` are recorded counts. `checks_passed`, `check_count` and the zero-based `first_failure` describe the recorded check outcomes. The export includes no individual test logs.

## What independent review can establish

The checker verifies unique assignments, the complete grid, paired lanes, the timeout, check counts, failure position, token sums and both comparisons. The CSV supports recounting these measurements. Regrading would require the original submissions, evaluator and test fixtures. Checking which text was selected, independently counting tokens or proving that the calls ran would also require separate source records. None of those private materials are included.
