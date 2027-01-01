"""Unit tests for Phase 3 visual explorer and guided tour generation."""

from __future__ import annotations

import json
import re
from pathlib import Path

from buddhi.codegraph.builder import build_code_graph
from buddhi.codegraph.tour import generate_tours
from buddhi.codegraph.visualizer import generate_visual_report
from buddhi.core.paths import code_graph_db_path


def _sample_repo(root: Path) -> tuple[Path, Path]:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "core.py").write_text(
        "def leaf() -> int:\n    return 1\n\ndef mid() -> int:\n    return leaf()\n",
        encoding="utf-8",
    )
    (root / "src" / "cli.py").write_text(
        "from src.core import mid\n\ndef main() -> int:\n    return mid()\n",
        encoding="utf-8",
    )
    db = code_graph_db_path(root)
    build_code_graph(root, db_path=db, include_git_history=False, register=False)
    return root, db


def test_visualizer_and_tour_self_contained(tmp_path: Path) -> None:
    repo, db = _sample_repo(tmp_path / "demo")
    t_res = generate_tours(repo, db)
    assert t_res["tour_count"] >= 1
    assert Path(t_res["tours_md"]).is_file()
    tours_data = json.loads(Path(t_res["tours_json"]).read_text(encoding="utf-8"))
    assert tours_data["tours"][0]["steps"]

    v_res = generate_visual_report(repo, db)
    html_path = Path(v_res["html_path"])
    report_path = Path(v_res["report_path"])
    assert html_path.is_file()
    assert report_path.is_file()

    html = html_path.read_text(encoding="utf-8")
    # Zero external CDN dependencies
    assert re.search(r"https?://", html) is None
    assert "Buddhi Graph Explorer" in html
    assert "findShortestPath" in html

    report = report_path.read_text(encoding="utf-8")
    assert "## God Nodes" in report
    assert "## Communities" in report
