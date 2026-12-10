from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from buddhi.cli import app

runner = CliRunner()


def test_init_scaffolds_asd_ste100_skill_and_rule(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "def hello() -> None:\n    pass\n", encoding="utf-8"
    )

    result = runner.invoke(app, ["init", str(tmp_path)])
    assert result.exit_code == 0

    skill_md = tmp_path / ".agents" / "skills" / "asd-ste100" / "SKILL.md"
    rules_ref = (
        tmp_path
        / ".agents"
        / "skills"
        / "asd-ste100"
        / "references"
        / "writing-rules.md"
    )
    examples_md = (
        tmp_path / ".agents" / "skills" / "asd-ste100" / "examples" / "before-after.md"
    )
    rule_md = tmp_path / ".agents" / "rules" / "asd-ste100.md"

    assert skill_md.is_file()
    assert rules_ref.is_file()
    assert examples_md.is_file()
    assert rule_md.is_file()

    skill_text = skill_md.read_text(encoding="utf-8")
    assert "name: asd-ste100" in skill_text
    assert "buddhi scripts ste-lint" in skill_text

    # Idempotency: user edits to scaffolded files are preserved on rerun
    skill_md.write_text("# custom user skill\n", encoding="utf-8")
    rule_md.write_text("# custom user rule\n", encoding="utf-8")

    rerun = runner.invoke(app, ["init", str(tmp_path)])
    assert rerun.exit_code == 0
    assert skill_md.read_text(encoding="utf-8") == "# custom user skill\n"
    assert rule_md.read_text(encoding="utf-8") == "# custom user rule\n"
