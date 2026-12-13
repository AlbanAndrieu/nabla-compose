"""Offline contracts for the inter-repository active portfolio."""
from __future__ import annotations

import ast
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/quality/check-roadmap-portfolio.py"


def load_module():
    spec = importlib.util.spec_from_file_location("roadmap_portfolio_check", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_portfolio_is_valid_without_network() -> None:
    module = load_module()
    entries, issues = module.audit(ROOT)
    assert not issues, issues
    assert len(entries) >= 19
    assert {'H17', 'H18', 'H19'}.issubset({item['id'] for item in entries})
    assert {item["priority"] for item in entries} == {"P0", "P1", "P2"}
    assert all(item["runtime"] != "ACCEPTED" for item in entries)
    assert "## Séquence approuvée — 14 novembre 2026" in (ROOT / "docs/roadmap-portfolio.md").read_text(encoding="utf-8")


def test_active_roadmap_has_a_single_canonical_worklist() -> None:
    """Do not reintroduce the 66 KB duplicated historical backlog."""
    active = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    portfolio = (ROOT / "docs/roadmap-portfolio.md").read_text(encoding="utf-8")
    index = (ROOT / "docs/README.md").read_text(encoding="utf-8")

    assert len(active) < 20_000
    assert "## Backlog arbitrable" not in active
    assert "[portefeuille H01–H21](roadmap-portfolio.md)" in active
    assert "## Ordre opérateur — 13 décembre 2026" in portfolio
    assert "| H17 | P0 |" in portfolio
    assert "| H13 | P0 |" in portfolio
    assert "| H18 | P1 |" in portfolio
    assert "| H08 | P2 |" in portfolio
    assert "## Séquence approuvée — 14 novembre 2026" in portfolio
    assert "| H01 | P0 |" in portfolio and "| H02 | P0 |" in portfolio
    assert "GATE CSI ATTEINTE" in portfolio
    assert "GATE sauvegarde ATTEINTE" in portfolio
    assert "| Quel travail prioriser ? | [Portefeuille H01–H21](roadmap-portfolio.md) |" in index
    assert "| Quel est le prochain gate ? | [Plan actif](roadmap.md) |" in index


def test_duplicate_or_invalid_status_fails_closed(tmp_path: Path) -> None:
    module = load_module()
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "roadmap-portfolio.md").write_text(
        "## Backlog arbitrable\n"
        "| H01 | P0 | compose | CODED | GREEN | contrôle |\n"
        "| H01 | P1 | fastapi | CODED | NOT_VERIFIED | contrôle |\n"
        "| H02 | P2 | compose | PLANNED | NOT_VERIFIED | contrôle |\n",
        encoding="utf-8",
    )
    _, issues = module.audit(tmp_path)
    assert any("duplicate" in issue for issue in issues)
    assert any("runtime status" in issue for issue in issues)
    assert any("approved execution" in issue for issue in issues)


def test_cli_json_and_check_are_read_only() -> None:
    portfolio = ROOT / "docs/roadmap-portfolio.md"
    before = portfolio.read_bytes()
    for option in ("--check", "--json", "--worklist"):
        result = subprocess.run(
            [sys.executable, str(TOOL), option],
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert result.returncode == 0, result.stderr
        if option == "--check":
            assert result.stdout.strip() == "PASS roadmap portfolio: 21 active items"
        elif option == "--json":
            assert [item["id"] for item in json.loads(result.stdout)] == [f"H{i:02d}" for i in range(1, 22)]
        else:
            assert [item["id"] for item in json.loads(result.stdout)] == ["H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18"]
        assert portfolio.read_bytes() == before


def test_blank_line_between_work_items_is_rejected(tmp_path: Path) -> None:
    module = load_module()
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "roadmap-portfolio.md").write_text(
        "## Backlog arbitrable\n"
        "| ID | Priority | Owner | Code | Runtime | Evidence |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| H01 | P0 | compose | CODED | NOT_VERIFIED | check |\n"
        "\n"
        "| H02 | P1 | fastapi | CODED | NOT_VERIFIED | check |\n"
        "\n## Séquence validée — H02 → H01 → H05\n",
        encoding="utf-8",
    )
    _, issues = module.audit(tmp_path)
    assert any("split by a blank line" in issue for issue in issues)



def test_active_portfolio_requires_complete_h01_to_h21_and_contiguous_table(tmp_path: Path) -> None:
    module = load_module()
    actual = (ROOT / "docs/roadmap-portfolio.md").read_text(encoding="utf-8")
    rows, issues = module.audit(ROOT)
    assert not issues, issues
    assert [row["id"] for row in rows] == [f"H{i:02d}" for i in range(1, 22)]

    # A paragraph inside the table silently splits Markdown rendering even
    # without blank lines. This was the exact H13/H14 regression.
    docs = tmp_path / "docs"
    docs.mkdir()
    with_commentary = actual.replace(
        "| H14 | P1 |",
        "> **H13** : suivi daté inséré au milieu du tableau\n| H14 | P1 |",
    )
    (docs / "roadmap-portfolio.md").write_text(with_commentary, encoding="utf-8")
    _, interrupted = module.audit(tmp_path)
    assert any("interrupted by prose" in issue for issue in interrupted)

    missing_h21 = actual.replace(
        next(line for line in actual.splitlines() if line.startswith("| H21 |")),
        "",
    )
    (docs / "roadmap-portfolio.md").write_text(missing_h21, encoding="utf-8")
    _, incomplete = module.audit(tmp_path)
    assert any("must keep H01–H21" in issue for issue in incomplete)


def test_approved_order_table_rejects_swapped_chantiers(tmp_path: Path) -> None:
    module = load_module()
    docs = tmp_path / "docs"
    docs.mkdir()
    rows = [
        f"| H{n:02d} | {priority} | compose | CODED | NOT_VERIFIED | check |"
        for n, priority in [(1, "P0"), (2, "P0"), (4, "P0"), (5, "P0"),
                            (12, "P1"), (13, "P1"), (16, "P2")]
    ]
    ordered = ["H02", "H01", "H04", "H05", "H12", "H13", "H16"]
    sequence = [
        f"| {index} | **{name} — probe** | test | gate |"
        for index, name in enumerate(ordered, 1)
    ]
    (docs / "roadmap-portfolio.md").write_text(
        "## Backlog arbitrable\n"
        + "\n".join(rows)
        + "\n\n## Séquence approuvée — 14 novembre 2026\n\n"
        + "\n".join(sequence)
        + "\n",
        encoding="utf-8",
    )
    _, issues = module.audit(tmp_path)
    assert any("approved execution table" in issue for issue in issues)

def test_priority_review_records_owner_decision_without_duplicate_backlog() -> None:
    """Owner decision note must not silently replace the single H01–H21 portfolio."""
    review = (ROOT / "docs/roadmap-priorities-review-2026-12-05.md").read_text(encoding="utf-8")
    active = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    assert "DÉCISION PROPRIÉTAIRE VALIDÉE" in review
    assert "H17 → H05 → H13 → H10 → H04 → H19 → H18" in review
    assert "24/7" in review and "NOT_RUN" in review
    assert all(not line.startswith("| H") for line in review.splitlines())
    assert "roadmap-priorities-review-2026-12-05.md" in active

def test_owner_order_and_triage_priority_never_diverge() -> None:
    """Agent item selection must not silently run the old pre-decision order."""
    module = load_module()
    tree = ast.parse((ROOT / "scripts/agent-pass-triage.py").read_text(encoding="utf-8"))
    assignment = next(node for node in tree.body
                      if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "PROJECTS"
                              for target in node.targets))
    projects = ast.literal_eval(assignment.value)
    assert projects["nabla-compose"]["priorities"] == module.ACTIVE_ORDER
    assert module.ACTIVE_ORDER == ("H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18")


def test_owner_priority_table_rejects_reordering(tmp_path: Path) -> None:
    """A Markdown reorder must fail before an agent silently chooses an outdated task."""
    module = load_module()
    source = (ROOT / "docs/roadmap-portfolio.md").read_text(encoding="utf-8")
    swapped = source.replace("| **2** | **H05 —", "| **2** | **H13 —", 1)
    swapped = swapped.replace("| **3** | **H13 —", "| **3** | **H05 —", 1)
    assert swapped != source
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "roadmap-portfolio.md").write_text(swapped, encoding="utf-8")
    _, issues = module.audit(tmp_path)
    assert any("current operator priority order" in issue for issue in issues)

def test_short_execution_index_has_exactly_the_approved_gate_order() -> None:
    """The short roadmap must not reintroduce H18 as a parallel priority."""
    module = load_module()
    active = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    ranks = re.findall(
        r"^\| \*\*([1-8])\*\* \| \*\*(H[0-9]{2}) —", active, re.M
    )
    assert ranks == [(str(rank), item) for rank, item in enumerate(module.ACTIVE_ORDER, 1)]
    assert "H19" == ranks[-2][1]
    assert "H18" == ranks[-1][1]
