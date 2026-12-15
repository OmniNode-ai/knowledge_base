"""Regrade the numeric test submissions and count all uniform six-input sets.

The fault conditions below say exactly when a seeded fault changes the correct
result. The scorer never treats text from the model as a program.
"""

import csv
from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ARMS = ("spec", "checklist", "example")
SCORES = (
    "correct",
    "wrong",
    "invalid",
    "duplicate",
    "detections",
    "corrected_detections",
)

# Inclusive integer domains in the argument order of the named functions.
DOMAINS = {
    "budget": ((0, 12), (0, 5), (0, 5), (0, 8)),
    "join": ((0, 9), (0, 9), (0, 4), (0, 1)),
    "lease": ((0, 9), (0, 9), (0, 4), (0, 4)),
    "retry": ((0, 8), (0, 5), (0, 5), (0, 12)),
    "vote": ((0, 6), (0, 6), (0, 4), (1, 10)),
    "watermark": ((0, 8), (0, 8), (0, 8), (0, 3)),
}


def budget(limit, inputs, outputs, request):
    remaining = limit - inputs - 2 * outputs
    grant = min(request, max(-1, remaining))
    swapped = limit - 2 * inputs - outputs
    return grant, (
        min(request, max(-1, swapped)) != grant,  # reverse credit rates
        remaining == 0,  # reject an exact zero balance
        remaining < 0,  # clamp a deficit to zero
        0 <= remaining < request,  # reject partial grants
        request == 0 and remaining < 0,  # waive deficits on zero requests
    )


def join(left, right, window, duplicate):
    gap = abs(left - right)
    fresh = duplicate == 0
    result = 1 + max(left, right) if gap <= window else -1
    return result if fresh else 0, (
        fresh and gap == window,  # exclude window boundary
        fresh and right > left + window,  # compare signed left minus right
        fresh and 0 < gap <= window,  # choose earlier instead of later time
        not fresh and gap > window,  # check window before duplication
        not fresh and gap > 0,  # drop duplicates only at equal times
    )


def lease(now, expires, owner, event):
    active = now < expires
    same = owner == event
    return int(active and same), (
        same and now == expires,  # include expiry instant
        active and event > owner,  # accept future epoch
        active and event < owner,  # accept stale epoch
        same and now != expires,  # reverse time comparison
        active and same and owner == 0,  # reject epoch zero
    )


def retry(now, used, limit, resume):
    available = used < limit
    delay = 1 << used
    due = now + delay
    answer = max(resume, due) if available else -1
    return answer, (
        used == limit,  # allow one extra attempt
        available and due + delay > answer,  # double the delay
        available and resume > now,  # start delay only after resume
        available and resume > due,  # ignore resume
        available and max(resume, now + used + 1) != answer,  # use a linear delay
    )


def vote(yes, no, abstain, quorum):
    total = yes + no + abstain
    quorate = total >= quorum
    choice = (yes > no) - (yes < no)
    return choice if quorate else -2, (
        quorate and yes + no < quorum,  # omit abstentions from quorum
        total == quorum,  # require strictly more than quorum
        quorate and yes == no,  # award ties to yes
        quorate and (yes > no + abstain) - (yes < no + abstain) != choice,
        not quorate and yes == no,  # check ties before quorum
    )


def watermark(previous, left, right, lag):
    slower = min(left, right)
    candidate = slower - lag
    output = max(previous, candidate)
    return output, (
        max(left, right) - lag > output,  # use faster partition
        left - lag > output,  # ignore right partition
        lag > 0 and previous > candidate,  # subtract lag after merging
        previous > max(0, candidate),  # drop the previous watermark
        slower > output,  # ignore lag
    )


RULES = {f.__name__: f for f in (budget, join, lease, retry, vote, watermark)}


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def outcome(task, inputs):
    value, differs = RULES[task](*inputs)
    require(len(differs) == 5 and all(type(x) is bool for x in differs), task)
    return value, sum(1 << i for i, flag in enumerate(differs) if flag)


def grade(task, rows):
    """Return disjoint row counts, two distinct-fault totals and a row audit."""

    def classify(row):
        if len(row) != 5:
            return "short"
        if any(
            not low <= item <= high
            for item, (low, high) in zip(row[:4], DOMAINS[task], strict=True)
        ):
            return "out_of_bounds"
        return "legal"

    kinds = [classify(row) for row in rows]
    frequency = Counter(
        row[:4] for row, kind in zip(rows, kinds, strict=True) if kind == "legal"
    )
    observed = corrected = 0
    audit = []
    for row, status in zip(rows, kinds, strict=True):
        proposed = row[4] if len(row) == 5 else ""
        reference = fault_ids = ""
        if status == "legal":
            key = row[:4]
            reference, mask = outcome(task, key)
            if frequency[key] > 1:
                status = "duplicate"
            else:
                corrected |= mask
                fault_ids = "|".join(str(i + 1) for i in range(5) if mask & (1 << i))
                if reference == proposed:
                    status = "correct"
                    observed |= mask
                else:
                    status = "wrong"
        audit.append((proposed, reference, status, fault_ids))
    counts = Counter(item[2] for item in audit)
    return (
        counts["correct"],
        counts["wrong"],
        counts["short"] + counts["out_of_bounds"],
        counts["duplicate"],
        observed.bit_count(),
        corrected.bit_count(),
    ), audit


def regrade(cells):
    results = {}
    table = [
        ["block", "position", "row", "proposed", "reference", "status", "fault_ids"]
    ]
    for key, task, _, _, items in cells:
        results[key], audit = grade(task, items)
        for i, details in enumerate(audit, 1):
            table.append(list(map(str, (*key, i, *details))))
    return results, table


def uniform(task):
    """Count six-element subsets by how many of the five faults they expose."""
    inputs = product(*(range(lo, hi + 1) for lo, hi in DOMAINS[task]))
    groups = Counter(outcome(task, x)[1] for x in inputs)
    # (sample size, union of exposed faults) -> number of distinct input sets
    counts = Counter({(0, 0): 1})
    for mask, size in groups.items():
        updated = counts.copy()  # take no inputs from this group
        for (n, seen), ways in counts.items():
            for take in range(1, min(size, 6 - n) + 1):
                updated[n + take, seen | mask] += ways * comb(size, take)
        counts = updated
    hist = [0] * 6
    for (n, seen), ways in counts.items():
        if n == 6:
            hist[seen.bit_count()] += ways
    total = comb(sum(groups.values()), 6)
    require(sum(hist) == total, f"Missing uniform samples for {task}")
    expected = Fraction(sum(i * n for i, n in enumerate(hist)), total)
    # Independent check of the mean via the probability of missing each fault.
    miss = [
        sum(n for mask, n in groups.items() if not mask & (1 << i)) for i in range(5)
    ]
    direct = sum(1 - Fraction(comb(n, 6), total) for n in miss)
    require(expected == direct, f"Uniform expectation disagrees for {task}")
    return hist, expected, Fraction(hist[5], total)


def submissions():
    with (HERE / "tests.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    require(
        rows[0] == "block position task guidance repeat row v1 v2 v3 v4 v5".split(),
        "Unexpected test header",
    )
    require(len(rows) == 433, "Expected exactly 432 numeric rows")
    cells = []
    for start in range(1, 433, 6):
        six = rows[start : start + 6]
        block, position, task, arm, rep = six[0][:5]
        key = (int(block), int(position))
        require(
            key == ((start - 1) // 18 + 1, (start - 1) // 6 % 3 + 1),
            f"Unexpected key {key}",
        )
        items = []
        for i, r in enumerate(six, 1):
            require(
                len(r) == 11 and r[:5] == six[0][:5] and int(r[5]) == i,
                f"Unexpected row {key}.{i}",
            )
            # A missing final field denotes exactly four submitted values.
            values = r[6:] if r[-1] else r[6:-1]
            items.append(tuple(int(v) for v in values))
        cells.append((key, task, arm, int(rep), items))
    planned = set(product(DOMAINS, ARMS, range(1, 5)))
    require(
        {(task, arm, rep) for _, task, arm, rep, _ in cells} == planned,
        "Missing condition",
    )
    for i in range(0, 72, 3):
        block = cells[i : i + 3]
        require(
            len({(row[1], row[3]) for row in block}) == 1,
            f"Unpaired block {i // 3 + 1}",
        )
    order = Counter((key[1], arm) for key, _, arm, _, _ in cells)
    require(
        all(order[pos, arm] == 8 for pos, arm in product((1, 2, 3), ARMS)),
        "Unbalanced order",
    )
    distinct = {(task, tuple(rows)) for _, task, _, _, rows in cells}
    require(len(distinct) == 71, "Unexpected number of distinct numeric replies")
    return cells


def main():
    # Complete all scoring before opening the expected per-reply counts.
    cells = submissions()
    results, audit = regrade(cells)
    with (HERE / "reference.csv").open(encoding="utf-8", newline="") as stream:
        for i, (reported, actual) in enumerate(
            zip(csv.reader(stream), audit, strict=True), 1
        ):
            require(reported == actual, f"Mismatch in reference.csv at line {i}")
    counts = Counter(row[5] for row in audit[1:])
    require(
        counts
        == {
            "correct": 284,
            "wrong": 103,
            "short": 24,
            "out_of_bounds": 12,
            "duplicate": 9,
        },
        "Unexpected row totals",
    )
    print("All 432 proposal rows match reference.csv.", dict(counts))
    with (HERE / "scores.csv").open(encoding="utf-8", newline="") as stream:
        recorded = list(csv.reader(stream))
    require(
        recorded[0] == ["block", "position", *SCORES] and len(recorded) == 73,
        "Unexpected scores file",
    )
    for key, row in zip(results, recorded[1:], strict=True):
        require(
            tuple(map(int, row)) == (*key, *results[key]),
            f"Mismatch in block {key[0]}, position {key[1]}",
        )
    totals = tuple(map(sum, zip(*results.values(), strict=True)))
    print("Regraded 72 replies and matched all saved per-reply scores.")
    print("Rows by outcome:", dict(zip(SCORES[:4], totals[:4], strict=True)))
    print("Guidance   detections  relabelled  complete  strict detections")
    for arm in ARMS:
        scores = [results[k] for k, _, a, _, _ in cells if a == arm]
        full = [x for x in scores if x[0] == 6]
        print(
            f"{arm:10} {sum(x[4] for x in scores):>9}/120 {sum(x[5] for x in scores):>8}/120 {len(full):>6}/24 {sum(x[4] for x in full):>12}/120"
        )
    rejected = [x for x in results.values() if x[2] + x[3] > 0]
    lost = sum(x[5] for x in rejected)
    five = sum(x[5] == 5 for x in rejected)
    require((len(rejected), lost, five) == (18, 50, 5), "Unexpected incomplete suites")
    print(
        f"Reference scoring rejected {len(rejected)} incomplete suites under the strict rule, removing {lost} detections. {five} of those suites had caught all five faults."
    )
    for label, idx, expected_scores in (
        ("Proposed answers", 4, (211, 89, 7)),
        ("Recomputed answers", 5, (272, 222, 24)),
    ):
        full = [
            x for x in results.values() if x[0] == 6 or (idx == 5 and x[2] + x[3] == 0)
        ]
        strict = sum(r[idx] for r in full)
        perfect = sum(r[idx] == 5 for r in full)
        require(
            (totals[idx], strict, perfect) == expected_scores,
            f"Unexpected totals for {label}",
        )
        print(
            f"{label}: usable {totals[idx]}/72 = {totals[idx] / 72:.3f}, strict {strict}/72 = {strict / 72:.3f}, complete suites catching all five {perfect}/72"
        )
    baseline = {t: uniform(t) for t in DOMAINS}
    print("Uniform six with correct labels. Counts by faults detected (0 through 5).")
    for task, (counts, avg, _) in baseline.items():
        print(f"{task:10} {float(avg):.6f}  {counts}")
    expected = mean(r[1] for r in baseline.values())
    perfect_prob = mean(r[2] for r in baseline.values())
    print(
        f"Equally weighted across rules: {float(expected):.6f} detections out of 5, {float(perfect_prob):.4%} caught all five."
    )
    require(
        round(expected, 6) == Fraction(3278837, 1000000)
        and round(perfect_prob, 6) == Fraction(174066, 1000000),
        "Unexpected published baseline",
    )


if __name__ == "__main__":
    main()
