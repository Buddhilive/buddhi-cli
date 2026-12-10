from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from buddhi.cli import app

runner = CliRunner()


def test_update_requires_initialized_agents_dir(tmp_path: Path) -> None:
    result = runner.invoke(app, ["update", str(tmp_path), "--yes"])
    assert result.exit_code == 1
    assert "buddhi init" in result.output.lower()


def test_update_preview_and_decline_makes_no_changes(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "def hello() -> None:\n    pass\n", encoding="utf-8"
    )
    init_res = runner.invoke(app, ["init", str(tmp_path)])
    assert init_res.exit_code == 0

    rule_md = tmp_path / ".agents" / "rules" / "asd-ste100.md"
    rule_md.write_text("# outdated custom edit\n", encoding="utf-8")

    # Decline confirmation
    res = runner.invoke(app, ["update", str(tmp_path)], input="n\n")
    assert res.exit_code == 0
    assert "asd-ste100.md" in res.output
    assert "cancelled" in res.output.lower()
    assert rule_md.read_text(encoding="utf-8") == "# outdated custom edit\n"


def test_update_confirm_overwrites_managed_and_preserves_memory_agents_and_custom(
    tmp_path: Path,
) -> None:
    (tmp_path / "main.py").write_text(
        "def hello() -> None:\n    pass\n", encoding="utf-8"
    )
    init_res = runner.invoke(app, ["init", str(tmp_path)])
    assert init_res.exit_code == 0

    # Modify Buddhi-managed files (should be overwritten)
    managed_rule = tmp_path / ".agents" / "rules" / "asd-ste100.md"
    managed_skill = tmp_path / ".agents" / "skills" / "asd-ste100" / "SKILL.md"
    managed_agent = tmp_path / ".agents" / "agents" / "terminal-runner.md"
    managed_rule.write_text("# stale rule\n", encoding="utf-8")
    managed_skill.write_text("# stale skill\n", encoding="utf-8")
    managed_agent.write_text("# stale agent\n", encoding="utf-8")

    # Modify protected files (must NEVER be overwritten)
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("# custom project AGENTS.md\n", encoding="utf-8")
    memory_md = tmp_path / ".agents" / "memory" / "MEMORY.md"
    memory_md.write_text("# custom project memory\n", encoding="utf-8")
    mcp_cfg = tmp_path / ".agents" / "mcp_config.json"
    mcp_cfg_before = mcp_cfg.read_text(encoding="utf-8")

    # Add user-created custom skill & rule (must NEVER be touched)
    custom_skill = tmp_path / ".agents" / "skills" / "my-custom-skill" / "SKILL.md"
    custom_skill.parent.mkdir(parents=True, exist_ok=True)
    custom_skill.write_text("# my custom skill\n", encoding="utf-8")
    custom_rule = tmp_path / ".agents" / "rules" / "my-custom-rule.md"
    custom_rule.write_text("# my custom rule\n", encoding="utf-8")

    res = runner.invoke(app, ["update", str(tmp_path)], input="y\n")
    assert res.exit_code == 0

    # Managed files were restored from templates
    assert managed_rule.read_text(encoding="utf-8") != "# stale rule\n"
    assert managed_skill.read_text(encoding="utf-8") != "# stale skill\n"
    assert managed_agent.read_text(encoding="utf-8") != "# stale agent\n"

    # Protected files were untouched
    assert agents_md.read_text(encoding="utf-8") == "# custom project AGENTS.md\n"
    assert memory_md.read_text(encoding="utf-8") == "# custom project memory\n"
    assert mcp_cfg.read_text(encoding="utf-8") == mcp_cfg_before
    assert custom_skill.read_text(encoding="utf-8") == "# my custom skill\n"
    assert custom_rule.read_text(encoding="utf-8") == "# my custom rule\n"


def test_update_yes_flag_skips_prompt(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "def hello() -> None:\n    pass\n", encoding="utf-8"
    )
    assert runner.invoke(app, ["init", str(tmp_path)]).exit_code == 0

    managed_rule = tmp_path / ".agents" / "rules" / "asd-ste100.md"
    managed_rule.write_text("# stale\n", encoding="utf-8")

    res = runner.invoke(app, ["update", str(tmp_path), "--yes"])
    assert res.exit_code == 0
    assert managed_rule.read_text(encoding="utf-8") != "# stale\n"
