# Experiments

Hypothesis-driven experiments with structured outcomes — confirmed, refuted, or inconclusive. Experiments are formal explorations: they state a hypothesis before running, define expected results, and record what actually happened.

A refuted experiment is as valuable as a confirmed one. The point is to make the exploration honest and inspectable, so that the same ground is not covered twice and the reasoning for current choices is traceable.

## The section today

There are no experiment records yet: this directory holds only this README and
[`_template.md`](_template.md), and the generated [type index](../indexes/by-type.md) has no
Experiment heading, because `scripts/generate_indexes.py` writes a heading only for a type
that has at least one record.

## What belongs here, and what does not

An experiment starts from a hypothesis and ends with a result. Work that does not test a
stated hypothesis goes elsewhere:

- an intended implementation path, with or without alternatives, is a plan in
  [`plans/`](../plans/README.md);
- a core assumption found to be wrong, and the model that replaced it, is a pivot in
  [`pivots/`](../pivots/README.md), which an experiment can feed;
- a decision taken is an ADR in [`adrs/`](../adrs/README.md).

The rule for placing any document is in [docs-taxonomy.md](../docs-taxonomy.md).

## Writing an experiment record

1. Copy [`_template.md`](_template.md) to `experiments/YYYY-MM-DD-kebab-title.md`.
2. Fill the front matter. `hypothesis` is required and is the "If X then Y" statement,
   written before the experiment runs.
3. Write the sections the template carries: Hypothesis, Setup, Expected Result, Actual
   Result, Conclusion, Lessons Learned, and Related Doctrine, Related ADRs and Related
   Pivots.
4. As the experiment moves on, change `status` from `proposed` to `active` to
   `completed`, and set `outcome` when it is completed.

The template starts with:

```yaml
type: experiment
status: proposed
hypothesis: "If X then Y"
outcome: null
```

The repository [README](../README.md) adds the evidence rule: an experiment is not concluded
until the evidence artifact exists and is referenced.

## Where this is enforced

`uv run python scripts/validate.py` runs in the `validate` job of
`.github/workflows/ci.yml`, and every rule below fails the build:

- **Front matter.** `ExperimentFrontmatter` in `scripts/validate.py` accepts
  `type: experiment`, `status` of `proposed`, `active` or `completed`, a required
  `hypothesis` string, and `outcome` of `confirmed`, `refuted`, `inconclusive` or null. The
  base model forbids extra fields, so a misspelled key is an error, not a silent extra.
- **File name.** `_NAMING_PATTERNS["experiments"]` requires the
  `YYYY-MM-DD-kebab-title.md` shape; the script's own comment calls the date
  "load-bearing identity" for a point-in-time record. `README.md` and `_template.md` are
  exempt.
- **References.** Every path in `refs:` must name an existing file.
- **Indexes.** `indexes/` must match what `scripts/generate_indexes.py` produces, so a new
  record lands with its regenerated indexes in the same change.

The validator does not tie `outcome` to `status`: it accepts `outcome: refuted` on a
`proposed` record. Keeping the two consistent is left to the author and the reviewer.
