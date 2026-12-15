# Qwen evaluation datasets · v1

These two studies use separate tasks. One regrades numeric test cases. The other recounts the results of running submitted code. Both use local Qwen serving labels.

| ID | Main result | Data and method |
|---|---|---|
| EV-01 | Qwen proposed 432 cases in 72 replies. Supplying the correct answers gave 272 detections with usable cases retained and 222 when incomplete replies earned zero. The denominator stays at 72. The means are 3.78 and 3.08 out of five. Uniformly sampling six distinct legal inputs with correct answers gives 3.28. | [Study and definitions](oracle/README.md) · [Proposals](oracle/tests.csv) · [Proposed and reference answers](oracle/reference.csv) · [Reply scores](oracle/scores.csv) · [Grading and exact random expectation](oracle/regrade.py) |
| EV-02 | On 12 paired coding tasks and variants, selecting a review note reduced measured input from 20,830 to 12,468 tokens. Output rose from 2,226 to 2,370. Both approaches passed the same 11 cases. | [Pair definitions](coding/README.md) · [24 primary assignments and 24 controls](coding/assignments.csv) · [Checker](coding/check_coding.py) |

## Check a local copy

Download this directory with subfolders intact. Read the scripts and run the following here with uv and Python 3.12 or newer already installed.

```sh
uv run --offline --no-project --no-cache python -I -B verify.py
```

The [runner](verify.py) checks [SHA-256 hashes](SHA256SUMS) and reruns both checkers. Compare [expected output](expected.txt). No API access or packages beyond the standard library are needed. The numeric test grader never executes a generated test. The assignment checker never runs model-written code.

## Scope

EV-01 retains the numeric submissions exactly as exported, including 24 rows with only four numbers. There is no safe way to infer the missing field. The rules, seeded faults and finite domains are visible for independent scoring. They should be retired from blind evaluations. Rescoring is exploratory. A new request for inputs alone might yield different choices.

EV-02 provides recorded check outcomes and token counters. A pass requires all checks and unchanged inputs under the recorded evaluator. There are 12 paired cases in the two-method comparison. The separate four-method comparison has 11 complete pairs because one control timed out. Independent code execution requires the original submissions, fixtures and evaluator. Model calls, tokenization and cost cannot be independently reconstructed from this export.

These sanitized first-party exports omit source submissions, prompts, free-form outputs, runtime receipts and service identifiers. Hashes check consistency against the supplied copy. OpenAI Codex assisted the analysis and tooling.

Cite the dataset ID, version and full commit of this directory. A changed dataset or scoring policy should receive a new version. See the [machine-readable index](index.json).

## Licenses

The [study data](LICENSE-DATA.txt) is CC BY 4.0. The Python checkers, including `verify.py`, are [MIT-licensed](LICENSE-MIT.txt).
