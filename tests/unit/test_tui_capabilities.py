"""Unit tests for CapabilityStore TUI helpers and Textual CapabilityGraphApp."""

from __future__ import annotations

import builtins
from pathlib import Path

import pytest
from typer.testing import CliRunner

from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.app import app as cli_app
from buddhi.core.models import CapabilityEdge


def test_store_get_incoming_edges_and_list_all(tmp_path: Path) -> None:
    store = CapabilityStore(tmp_path / "cap.db")
    base, _ = store.upsert_capability(
        name="base-skill",
        cap_type="skill",
        scope="global",
        summary="Base skill",
        body="Base body",
        enabled=True,
    )
    store.upsert_capability(
        name="base-skill",
        cap_type="skill",
        scope="repo:abcd1234",
        summary="Shadowed repo override",
        body="Repo body",
        enabled=True,
    )
    store.upsert_capability(
        name="disabled-skill",
        cap_type="skill",
        scope="global",
        summary="Disabled skill",
        body="Disabled body",
        enabled=False,
    )
    parent, _ = store.upsert_capability(
        name="parent-wf",
        cap_type="workflow",
        scope="global",
        summary="Parent workflow",
        body="Workflow body",
        edges=[
            CapabilityEdge(
                source_id="global:workflow:parent-wf",
                target_id=base.id,
                relation="requires_skill",
            )
        ],
    )

    assert store.get_incoming_edges([]) == []
    incoming = store.get_incoming_edges([base.id])
    assert len(incoming) == 1
    assert incoming[0].source_id == parent.id
    assert incoming[0].relation == "requires_skill"

    eff_ids = {n.id for n in store.list_effective(repo_scope="repo:abcd1234")}
    assert "repo:abcd1234:skill:base-skill" in eff_ids
    assert "global:skill:base-skill" not in eff_ids
    assert "global:skill:disabled-skill" not in eff_ids

    all_ids = {n.id for n in store.list_all()}
    assert "repo:abcd1234:skill:base-skill" in all_ids
    assert "global:skill:base-skill" in all_ids
    assert "global:skill:disabled-skill" in all_ids


def test_cli_tui_missing_textual_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def _fake_import(name: str, *args, **kwargs):
        if name == "buddhi.cli.tui_capabilities" or name.startswith("textual"):
            raise ImportError("No module named 'textual'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    runner = CliRunner()
    for args in (["tui"], ["capabilities", "tui"]):
        result = runner.invoke(cli_app, args)
        assert result.exit_code == 1
        assert "Textual is not installed" in result.output


@pytest.mark.asyncio
async def test_tui_browse_filter_and_toggle_all(tmp_path: Path) -> None:
    pytest.importorskip("textual")
    from textual.widgets import DataTable, Input, Static

    from buddhi.cli.tui_capabilities import CapabilityGraphApp

    store = CapabilityStore(tmp_path / "cap.db")
    store.upsert_capability(
        name="alpha-tool",
        cap_type="skill",
        scope="global",
        summary="Alpha helper skill",
        body="# Alpha\nDetails here.",
        enabled=True,
    )
    store.upsert_capability(
        name="hidden-cap",
        cap_type="skill",
        scope="global",
        summary="Disabled hidden skill",
        body="Hidden body",
        enabled=False,
    )

    app = CapabilityGraphApp(store, repo_scope="repo:abcd1234")
    async with app.run_test(size=(100, 30)) as pilot:
        table = app.query_one("#cap-table", DataTable)
        assert table.row_count == 1
        assert "Alpha helper skill" in str(app.query_one("#detail-meta", Static).render())

        await pilot.press("v")
        await pilot.pause()
        assert table.row_count == 2

        search = app.query_one("#search-input", Input)
        search.value = "hidden"
        await pilot.pause()
        assert table.row_count == 1
        assert "hidden-cap" in str(app.query_one("#detail-meta", Static).render())


@pytest.mark.asyncio
async def test_tui_add_file_import_and_remove(tmp_path: Path) -> None:
    pytest.importorskip("textual")
    from textual.widgets import Button, Checkbox, DataTable, Input, Static

    from buddhi.cli.tui_capabilities import AddCapabilityModal, CapabilityGraphApp

    store = CapabilityStore(tmp_path / "cap.db")
    skill_dir = tmp_path / "imported-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\nname: imported-skill\ndescription: Imported from file\ntags: [demo]\n---\n\n# Body\n",
        encoding="utf-8",
    )

    app = CapabilityGraphApp(store, repo_scope="repo:abcd1234")
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.press("a")
        await pilot.pause()
        assert isinstance(app.screen, AddCapabilityModal)

        # Missing file shows inline error without closing modal
        path_input = app.screen.query_one("#add-path", Input)
        path_input.value = str(tmp_path / "does-not-exist.md")
        await pilot.click("#add-submit")
        await pilot.pause()
        assert isinstance(app.screen, AddCapabilityModal)
        assert "File not found" in str(app.screen.query_one("#add-error", Static).render())

        # Valid skill dir imports via Enter submit and closes modal
        path_input.value = str(skill_dir)
        path_input.focus()
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()

        added_id = "repo:abcd1234:skill:imported-skill"
        assert store.get_by_id(added_id) is not None
        assert app.query_one("#cap-table", DataTable).row_count == 1

        # Add a dependent workflow so normal delete is blocked
        store.upsert_capability(
            name="dep-wf",
            cap_type="workflow",
            scope="repo:abcd1234",
            summary="Depends on imported-skill",
            body="body",
            edges=[
                CapabilityEdge(
                    source_id="repo:abcd1234:workflow:dep-wf",
                    target_id=added_id,
                    relation="requires_skill",
                )
            ],
        )
        await pilot.press("r")
        await pilot.pause()

        # Select imported-skill row (index 0: skill sorts before workflow)
        table = app.query_one("#cap-table", DataTable)
        table.move_cursor(row=0)
        await pilot.pause()

        await pilot.press("d")
        await pilot.pause()
        assert app.screen.query_one("#remove-force", Checkbox) is not None

        # Without force: blocked with error
        await pilot.click("#remove-confirm")
        await pilot.pause()
        assert "has_dependents" in str(app.screen.query_one("#remove-error", Static).render())
        assert store.get_by_id(added_id) is not None

        # With force: succeeds
        force_cb = app.screen.query_one("#remove-force", Checkbox)
        force_cb.value = True
        await pilot.pause()
        app.screen.query_one("#remove-confirm", Button).press()
        await pilot.pause()
        assert store.get_by_id(added_id) is None
        assert len(app.screen.query(Button)) == 0
