"""Pages the accuracy audit found out of date carry a correction or their true status."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _page(relpath: str) -> tuple[dict, str]:
    _, frontmatter, body = (ROOT / relpath).read_text().split("---\n", 2)
    return yaml.safe_load(frontmatter), body


def test_evidence_doctrine_does_not_list_ticket_comments_as_evidence() -> None:
    _, body = _page("doctrine/evidence-is-first-class-output.md")
    assert "- Linear comments or attachments" not in body
    assert "not themselves evidence of current behaviour" in body
    assert "receipt.json" in body


def test_registry_record_notes_that_the_second_projection_now_exists() -> None:
    meta, body = _page("adrs/ADR-0004-registry-owned-consumer-surface.md")
    assert meta["status"] == "accepted"
    assert "> **Status note (2026-12-22):**" in body
    assert "`node_service_registry` table now exists" in body


def test_benchmark_record_notes_that_the_harness_exists() -> None:
    meta, body = _page("adrs/ADR-0018-delegation-graded-benchmark-ladder.md")
    assert meta["status"] == "proposed"
    assert "> **Status note (2026-12-22):**" in body
    assert "`benchmarks/delegation_ladder`" in body


def test_superseded_json_type_workaround_is_deprecated() -> None:
    meta, body = _page("reference/omnibase-infra-adr-any-type-pydantic-workaround.md")
    assert meta["status"] == "deprecated"
    assert "> **Deprecated:" in body


def test_llm_cost_record_is_marked_stale() -> None:
    meta, body = _page("reference/omnibase-infra-adr-llm-cost-tracking-spi.md")
    assert meta["status"] == "stale"
    assert "> **Stale:" in body
