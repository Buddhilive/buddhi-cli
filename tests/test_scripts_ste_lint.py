from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from buddhi.cli import app
from buddhi.scripts import ste_lint

runner = CliRunner()


def test_ste_lint_selftest_passes() -> None:
    result = runner.invoke(app, ["scripts", "ste-lint", "--selftest"])
    assert result.exit_code == 0
    assert "selftest OK" in result.output


def test_ste_lint_detects_violations_and_returns_json(tmp_path: Path) -> None:
    target = tmp_path / "bad.md"
    target.write_text(
        "We will spin up a seamless service; it works.\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["scripts", "ste-lint", str(target), "--json"])
    assert result.exit_code == 1
    payload = json.loads(result.output)
    rules = {finding["rule"] for finding in payload["violations"]}
    assert "semicolon" in rules
    assert "phrasal-verb" in rules
    assert "marketing-adjective" in rules


def test_ste_lint_preserves_protected_modality(tmp_path: Path) -> None:
    target = tmp_path / "hedge.md"
    target.write_text("The request may have failed.\n", encoding="utf-8")

    result = runner.invoke(app, ["scripts", "ste-lint", str(target), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["violations"] == []


def test_ste_lint_baseline_and_disable(tmp_path: Path) -> None:
    target = tmp_path / "legacy.md"
    target.write_text("First; second.\n", encoding="utf-8")

    baseline_ok = runner.invoke(
        app, ["scripts", "ste-lint", str(target), "--baseline", "1"]
    )
    assert baseline_ok.exit_code == 0

    disabled_ok = runner.invoke(
        app, ["scripts", "ste-lint", str(target), "--disable", "semicolon"]
    )
    assert disabled_ok.exit_code == 0


def test_ste_lint_stdin_and_usage_errors(tmp_path: Path) -> None:
    stdin_res = runner.invoke(
        app, ["scripts", "ste-lint", "--json"], input="Short clear sentence.\n"
    )
    assert stdin_res.exit_code == 0
    assert json.loads(stdin_res.output)["count"] == 0

    missing = tmp_path / "missing.md"
    missing_res = runner.invoke(app, ["scripts", "ste-lint", str(missing)])
    assert missing_res.exit_code == 2

    bad_rule_res = runner.invoke(
        app, ["scripts", "ste-lint", "--disable", "not-a-rule"]
    )
    assert bad_rule_res.exit_code == 2

    findings, words = ste_lint.lint("Open the file.")
    assert findings == []
    assert words == 3
