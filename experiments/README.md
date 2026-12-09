# Experiments

Hypothesis-driven experiments with structured outcomes — confirmed, refuted, or inconclusive. Experiments are formal explorations: they state a hypothesis before running, define expected results, and record what actually happened.

A refuted experiment is as valuable as a confirmed one. The point is to make the exploration honest and inspectable, so that the same ground is not covered twice and the reasoning for current choices is traceable.

## The section today

There are no experiment records yet: this directory holds only this README and
[`_template.md`](_template.md), and the generated [type index](../indexes/by-type.md) has no
Experiment heading.

## What belongs here, and what does not

An experiment starts from a hypothesis and ends with a result. Work that does not test a
stated hypothesis goes elsewhere: an intended implementation path, with or without
alternatives, is a plan in [`plans/`](../plans/README.md), and a decision taken is an ADR
in [`adrs/`](../adrs/README.md). The rule for placing any document is in
[docs-taxonomy.md](../docs-taxonomy.md).

## Writing an experiment record

1. Copy [`_template.md`](_template.md) to `experiments/YYYY-MM-DD-kebab-title.md`.
2. Fill the front matter. `hypothesis` is required and is the "If X then Y" statement,
   written before the experiment runs.
3. Write the sections the template carries: Hypothesis, Setup, Expected Result, Actual
   Result, Conclusion, Lessons Learned, and Related Doctrine, Related ADRs and Related
   Pivots.
4. As the experiment moves on, change `status` from `proposed` to `active` to
   `completed`, and set `outcome` when it is completed.
5. Run `uv run python scripts/validate.py` before you open a pull request. The `validate`
   job in `.github/workflows/ci.yml` runs the same script, and any error it reports fails
   the build.

The repository [README](../README.md) adds the evidence rule: an experiment is not concluded
until the evidence artifact exists and is referenced.
