---
type: reference
status: current
date: "2026-02-24"
title: "Cross-Repo Merge Dependency Graph"
topics: [ci, merge-ordering, cross-repo, release-coordination]
refs: [adrs/ADR-0034-core-infra-dependency-boundary.md]
---

# Cross-Repo Merge Dependency Graph

OmniNode's Python packages live in separate repositories that depend on each other through
published releases. When one change spans several repositories, the order in which the pull
requests merge is decided by those dependencies: an upstream package has to merge, and be
released, before a downstream repository can raise its version floor and use the change.
This page gives the dependency order and the merge rules that follow from it.

## The declared order

The order is not a convention kept in people's heads. It is a data file in `omnibase_core`,
`src/omnibase_core/contracts/repo_layers.yaml`, which gives each repository a layer number.
A repository may depend only on repositories at a strictly lower layer, and two repositories
on the same layer may not depend on each other. The public repositories sit on these layers:

| Layer | Repository | Python distribution |
|---|---|---|
| 1 | `omnibase_core` | `omnibase-core` |
| 2 | `omnibase_spi` | `omnibase-spi` |
| 2 | `onex_change_control` | `onex-change-control` (the file marks it as being retired) |
| 3 | `omnibase_infra` | `omnibase-infra` |
| 4 | `omnimemory` | `omninode-memory` |
| 5 | `omnimarket` | `omnimarket` |
| 6 | `omniintelligence` | `omninode-intelligence` |
| 7 | `omniclaude` | `omninode-claude` |
| 8 | `omnidash`, `omniweb` | none (not Python packages) |

The file also lists a few higher layers for repositories that are not public, and a
`retired` list of repositories that no repository may reference at all.

```mermaid
graph TD
    CORE["omnibase_core<br/><i>models, node archetypes, contracts</i>"]
    SPI["omnibase_spi<br/><i>protocols</i>"]
    INFRA["omnibase_infra<br/><i>runtime, event bus, persistence</i>"]
    MEM["omnimemory"]
    MARKET["omnimarket"]
    INTEL["omniintelligence"]
    CLAUDE["omniclaude"]

    CORE --> SPI
    CORE --> INFRA
    SPI --> INFRA
    INFRA --> MEM
    MEM --> MARKET
    INFRA --> MARKET
    MARKET --> INTEL
    MARKET --> CLAUDE
```

An arrow points from a package to a repository that depends on it. The arrows match the
`[project]` dependencies each repository declares on its default branch:

- `omnibase_core` depends on none of the others.
- `omnibase_spi` depends on `omnibase-core`.
- `omnibase_infra` depends on `omnibase-core` and `omnibase-spi`.
- `omnimemory` (`omninode-memory`) depends on `omnibase-core`, `omnibase-spi` and `omnibase-infra`.
- `omnimarket` depends on `omnibase-core`, `omnibase-spi`, `omnibase-infra` and `omninode-memory`.
- `omniintelligence` depends on `omnibase-core`, `omnibase-infra` and `omnimarket`.
- `omniclaude` depends on `omnibase-core`, `omnibase-spi`, `omnibase-infra` and `omnimarket`.
- `omnidash` and `omniweb` have no Python dependency on the others.

The same staircase for the three platform packages is explained in
[the repository map](../architecture/repository-map-and-runtime-concepts.md), and the
boundary between core and infra in
[ADR-0034](../adrs/ADR-0034-core-infra-dependency-boundary.md).

## How the order is enforced

`omnibase_core` ships a dependency-direction check as a node,
`omnibase_core.nodes.node_dependency_direction_check_effect`. It reads `repo_layers.yaml`
and nothing else to decide direction, and it looks at every channel through which one
repository can reach another: Python imports, `pyproject.toml` dependencies, extras, groups
and uv sources, requirements files, Dockerfile installs and clones, workflow checkouts, and
scripts that install, clone or fetch.

In `omnibase_core` it runs as the `check-dependency-direction` pre-commit hook and as a
step of the repository's CI. `omnibase_core` also publishes it as a reusable workflow,
`.github/workflows/dependency-direction.yml`, which another repository can call to check
its own tree; the other public repositories do not call it in their CI yet, so for them the
order is a rule to follow rather than a gate.

Violations that already existed are recorded in a baseline file,
`.onex_ratchets/dependency_direction_baseline.yaml`, in the repository being checked, and
that baseline may only shrink. A new dependency on a same-layer or higher-layer repository
fails the check.

## Merge rules that follow from the order

Downstream repositories pin upstream packages by version range (for example
`"omnibase-core>=0.47.72,<0.48.0"` in `omnibase_spi`), not by branch. A change in an upstream
repository therefore reaches a downstream one only after it is released, and the downstream
repository raises its floor to the first release that carries it. The `pyproject.toml`
comments in `omnimarket` record each floor raise with the release that made it necessary.

1. **Merge from the lowest layer up.** A change that touches `omnibase_core` and
   `omnibase_infra` merges in core first. A change that touches `omnibase_spi` and
   `omnibase_core` also merges in core first: spi imports core, not the other way round.
2. **Release before the downstream floor moves.** The downstream pull request that needs
   the new upstream code raises its version floor to the upstream release that contains it.
   Until that release is published, the downstream change cannot resolve.
3. **Stay inside the declared range.** Raising a floor past the upper bound of a range (a
   new minor line such as `0.48`) is a change to every repository that pins the package,
   not a one-line bump.
4. **Say so in the pull request.** When a pull request needs an upstream release, name the
   upstream change and the release in its description so a reviewer can check the order.

Changes that touch no shared model, protocol, topic, migration or version pin are
independent, and their pull requests can merge in any order.

## Common cases

**A new protocol with an implementation:**

```
1. omnibase_core   — any model types the protocol's signatures need
2. omnibase_spi    — the protocol, depending on the released core
3. omnibase_infra  — the implementation, with raised core and spi floors
```

**A capability in omnimarket that a coding-agent hook uses:**

```
1. omnimarket  — the node, then a release
2. omniclaude  — the hook, with the omnimarket floor raised to that release
```

## Related Documentation

- [ADR-0034](../adrs/ADR-0034-core-infra-dependency-boundary.md) — Core-Infra Dependency Boundary
- [Repository map and runtime concepts](../architecture/repository-map-and-runtime-concepts.md)
- [Repository registry](repository-registry.md)
