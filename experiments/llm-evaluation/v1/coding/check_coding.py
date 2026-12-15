"""Recount the 12 paired coding cases from public-safe assignment summaries."""

import csv
import re
from itertools import product
from pathlib import Path

DATA = Path(__file__).with_name("assignments.csv")
CHECKS = {"C1": 49, "C2": 49, "O1": 32, "O2": 32, "R1": 37, "R2": 45}
ARMS = {
    "F": "Full records",
    "G": "Selected review",
    "C": "Fixed review + example",
    "D": "Ordered events",
}
CASES = tuple(product(CHECKS, "AB"))
MEASURES = "input_tokens output_tokens total_tokens checks_passed check_count first_failure".split()
KEY = "phase task variant repetition arm".split()
HEADER = ["assignment_id", *KEY, "lane", "delivery", *MEASURES]


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def read_table(path: Path) -> dict:
    table = {}
    expected = {
        f"main-{task}-{variant}-1-{arm}" for task, variant in CASES for arm in ARMS
    }
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(reader.fieldnames == HEADER, "Incorrect columns")
        for row in reader:
            location = f"Line {reader.line_num}"
            require(
                None not in row and None not in row.values(),
                f"{location} has missing or extra fields",
            )
            key = row["assignment_id"]
            require(
                key in expected and key == "-".join(row[k] for k in KEY),
                f"{location} has an invalid ID",
            )
            require(
                row["phase"] == "main"
                and row["task"] in CHECKS
                and row["variant"] in {"A", "B"}
                and row["repetition"] == "1"
                and row["arm"] in ARMS,
                f"{key} has invalid labels",
            )
            expected.remove(key)
            require(row["lane"] in ("1", "2"), f"{key} has invalid lane")
            table[row["task"], row["variant"], row["arm"]] = row
            if key == "main-C1-A-1-C":
                require(
                    row["delivery"] == "timeout"
                    and all(row[m] == "" for m in MEASURES),
                    "The timeout must carry no scores or token counts",
                )
                continue
            require(row["delivery"] == "delivered", f"{key} missing delivery")
            for field in MEASURES:
                if field == "first_failure" and row[field] == "":
                    row[field] = None
                    continue
                require(
                    bool(re.fullmatch(r"0|[1-9][0-9]*", row[field])),
                    f"{key} invalid {field}",
                )
                row[field] = int(row[field])
            inp, out = row["input_tokens"], row["output_tokens"]
            require(
                inp > 0 and out > 0 and inp + out == row["total_tokens"],
                f"{key} token mismatch",
            )
            count, passed, first = (
                row["check_count"],
                row["checks_passed"],
                row["first_failure"],
            )
            require(
                count == CHECKS[row["task"]] and passed <= count,
                f"{key} invalid checks",
            )
            require(
                (passed == count and first is None)
                or (passed < count and first is not None and first <= passed),
                f"{key} inconsistent failure index",
            )
    require(not expected, f"Missing assignments {sorted(expected)}")
    for task, variant in CASES:
        require(
            len({table[task, variant, arm]["lane"] for arm in ARMS}) == 1,
            f"Lane mismatch {task}/{variant}",
        )
    return table


def compare(table: dict, arms: str, expected: dict) -> None:
    cases = [
        (t, v)
        for t, v in CASES
        if all(table[t, v, a]["delivery"] == "delivered" for a in arms)
    ]
    n = len(cases)
    print(f"{n} matched cases across {len(arms)} methods")
    totals = {}
    for a in arms:
        rows = [table[t, v, a] for t, v in cases]
        passed = sum(
            r["checks_passed"] == r["check_count"] and r["first_failure"] is None
            for r in rows
        )
        inputs = sum(r["input_tokens"] for r in rows)
        outputs = sum(r["output_tokens"] for r in rows)
        totals[a] = (passed, inputs, outputs)
        print(
            f"  {a} {ARMS[a]:24}  {passed}/{n} passed  {inputs:,} input  {outputs:,} output"
        )
    saved = totals["F"][1] - totals["G"][1]
    extra = totals["G"][2] - totals["F"][2]
    print(
        f"  Selected review saved {saved:,} input tokens ({saved / totals['F'][1]:.1%}) and used {extra:+,} output."
    )
    require(totals == expected, "Totals differ from the report")


def main() -> None:
    table = read_table(DATA)
    compare(table, "FG", {"F": (11, 20830, 2226), "G": (11, 12468, 2370)})
    for arm in "FG":
        failure = table["R2", "B", arm]
        require(
            (failure["checks_passed"], failure["first_failure"]) == (17, 3),
            "Failure details changed",
        )
    print("  Both methods missed R2/B with 17 of 45 checks passed.")
    compare(
        table,
        "FGCD",
        {
            "F": (10, 19352, 2103),
            "G": (10, 11695, 2247),
            "C": (11, 11618, 2340),
            "D": (11, 12071, 2128),
        },
    )
    print("  Four-way comparison omits C1/A because the fixed review timed out.")


if __name__ == "__main__":
    main()
