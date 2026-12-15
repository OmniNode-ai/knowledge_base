# Regrade 432 Qwen test proposals

The same model inputs scored **3.78 faults out of five** when we supplied reference answers and kept usable cases. Giving every incomplete reply zero dropped the mean to **3.08**. Uniformly choosing six different legal inputs and supplying reference answers gives **3.28** under either policy. This compares two ways of scoring the same replies. A new request for inputs alone could yield different cases.

## Run the offline check

From this folder, with Python 3.12 or newer and uv, run

```sh
uv run --offline --no-project --no-cache python -I -B regrade.py
```

[regrade.py](regrade.py) uses only the Python standard library. It reads three local CSV files and stops on a mismatch. It computes reference answers, determines which of the five seeded faults each eligible input exposes and independently counts the uniform baseline. All model submissions are parsed as integers. No model call, credentials or network connection is needed.

## Find a row by hand

Open `tests.csv` at block 1, position 1, row 2. The watermark inputs are 3, 5, 7 and 2. Both the previous watermark and the smaller partition time minus lag equal 3. The submitted answer was 5. That row earns no credit in the original score. With the reference answer it exposes two faults, using the faster partition and forgetting the lag. The entire six-row reply had two correct labels and four wrong ones. It detected two distinct faults originally and all five after regrading.

## How to read the exports

- Each of 24 blocks covers one task and one repetition. Positions 1–3 give the order of the three prompt variants. They used the specification alone, a checklist, or a worked example from a different rule. Each variant appears eight times at each position across all blocks.
- [tests.csv](tests.csv) preserves six rows per reply. For a well-formed row, v1–v4 are the arguments in the order below and v5 is the proposed integer answer. A blank v5 marks a row containing only four numbers. We retained the submitted order without inferring which value was omitted.
- [reference.csv](reference.csv) joins to the submitted rows by `block`, `position` and `row`. It repeats the proposed answer and adds the computed one, the row status and the fault IDs that a reference answer would detect. IDs are numbered 1–5 in the order in the table below, separated by `|`. Only `correct` rows count for the original score. Both `correct` and `wrong` rows count when we supply answers. A blank reference indicates a short or out-of-bounds submission. Duplicates have a reference answer but earn no credit. A blank fault list also occurs for eligible rows that expose no faults.
- [scores.csv](scores.csv) holds the original per-reply counts and the earlier regrade, keyed by block and position. The checker calculates its own scores first and then opens this file for comparison. The two detection columns count distinct faults out of five.
- The 72 replies carried the local serving label Qwen4-35B-A3B. One six-row numeric sequence appeared twice for the same task. Both are included. Only six distinct rules were tested. The numeric export supports independent rescoring. It cannot authenticate model execution, reproduce prompts, verify token metering or predict performance on new rules.

The sanitized export supplied `tests.csv` and `scores.csv` unchanged. The checker extends the exported grading code with a row audit and an independent calculation of the mean. The new `reference.csv` is a calculated worksheet, so its agreement with the checker verifies consistency only. The rule definitions below and the numeric proposals are enough to write a separate scorer.

## Rules

All ranges include both endpoints. The functions in `regrade.py` return the correct answer and five Boolean conditions, in the fault order below. A true condition means that the specified fault changes the result on this input. These are independent behavioral descriptions of synthetic defects.

| Rule | Inputs in order | Correct answer | Five seeded changes |
|---|---|---|---|
| Budget | limit 0–12, inputs 0–5, outputs 0–5, request 0–8 | Subtract inputs and twice outputs from the limit. If negative, return −1. Otherwise return the smaller of the balance and request. | Swap rates, reject zero balance, clamp debt to zero, reject partial grants, waive debt for zero requests. |
| Join | left 0–9, right 0–9, window 0–4, duplicate 0–1 | Return 0 for a duplicate. Otherwise return −1 if the absolute time gap exceeds the window, or the later time plus one. | Exclude window boundary, use left minus right without absolute value, use earlier time, check window before duplication, suppress duplicates only at equal times. |
| Lease | now 0–9, expiry 0–9, holder epoch 0–4, event epoch 0–4 | Return 1 only before expiry with matching epochs. Otherwise return 0. | Include expiry, accept future epoch, accept stale epoch, reverse the time comparison, treat epoch zero as unset. |
| Retry | now 0–8, used 0–5, limit 0–5, resume 0–12 | At or above the limit return −1. Otherwise return `max(resume, now + 2**used)`. | Allow one extra attempt, double the delay, add delay after the later of now and resume, ignore resume, use used plus one as delay. |
| Vote | yes 0–6, no 0–6, abstain 0–4, quorum 1–10 | Below quorum return −2. Count all votes toward quorum. Otherwise return 1, 0 or −1 for a yes majority over no, a tie or a no majority over yes. | Omit abstentions from quorum, require more than quorum, count ties as yes, count abstentions as no, check ties before quorum. |
| Watermark | previous 0–8, left 0–8, right 0–8, lag 0–3 | Take the larger of previous and the smaller partition time minus lag. | Choose faster partition, ignore right, subtract lag after taking the maximum, replace previous with zero, ignore lag. |

## Scoring and expected output

Reject short rows and values outside the input bounds. Remove every member of any repeated input group within a reply, regardless of its proposed answer. Of 432 rows, 24 were short, 12 other rows had illegal inputs and nine belonged to repeated groups. Of the 387 remaining rows, 284 answers were right and 103 were wrong.

A test can expose several faults. Count each distinct fault once per reply. For the original score, strict scoring requires six eligible cases with correct proposed answers. For the regrade, replace each eligible answer with the reference value, then require six eligible inputs for the strict score. In both cases a reply that fails this requirement receives zero under strict scoring. All 72 replies stay in the denominator.

After supplying reference answers, 18 replies still contained short, out-of-bounds or duplicate cases. The usable rows in those replies exposed 50 faults in total. Five of the 18 replies caught all five faults. Giving those 18 replies zero changes the numerator from 272 to 222.

| Answers | Keep usable cases | Require all six | Complete suites catching all five |
|---|---:|---:|---:|
| Proposed | 211/72 = 2.931 | 89/72 = 1.236 | 7/72 |
| Recomputed | 272/72 = 3.778 | 222/72 = 3.083 | 24/72 |

## Exact random comparison

For the random comparison, give each rule six distinct uniformly drawn legal inputs and correct answers. Enumerate each legal input once and group the inputs by which faults they expose. If a group has n inputs, choosing k from it gives exactly C(n,k) ways to add those faults. The program accumulates these counts by sample size and union of faults. It checks that the six-input histogram sums to C(domain size,6) for each rule. Average the six rule-specific results equally. The exact mean rounds to **3.278837** and the probability of detecting all five rounds to **17.4066%**. No random sampling or inference is required.

The checker also computes that mean a second way. For one rule with N legal inputs, if M inputs miss a particular fault, the chance that six distinct inputs expose the fault is `1 − C(M,6)/C(N,6)`. Sum the five probabilities for each rule, then average the six results equally. The two calculations must agree exactly.
