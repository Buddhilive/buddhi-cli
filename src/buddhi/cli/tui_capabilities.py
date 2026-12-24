"""Optional Textual TUI for viewing, adding (file import), and removing capabilities."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Markdown,
    Select,
    Static,
)

from buddhi.capabilities.migrate import _first_summary_line, _parse_frontmatter
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.models import CAPABILITY_TYPES, DAG_CHECK_RELATIONS, CapabilityNode
from buddhi.core.security import ValidationError

_TYPE_OPTIONS: list[tuple[str, str]] = [("All types", "all")] + [
    (t, t) for t in CAPABILITY_TYPES
]
_SCOPE_OPTIONS: list[tuple[str, str]] = [
    ("All scopes", "all"),
    ("Global", "global"),
    ("Repo", "repo"),
]
_ADD_TYPE_OPTIONS: list[tuple[str, str]] = [(t, t) for t in CAPABILITY_TYPES]
_ADD_SCOPE_OPTIONS: list[tuple[str, str]] = [("Repo", "repo"), ("Global", "global")]


class AddCapabilityModal(ModalScreen[CapabilityNode | None]):
    """Import a capability from a Markdown file or skill directory (mirrors CLI `add`)."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    DEFAULT_CSS = """
    AddCapabilityModal {
        align: center middle;
    }
    #add-dialog {
        width: 76;
        height: auto;
        max-height: 90%;
        padding: 1 2;
        border: thick $accent;
        background: $surface;
        overflow-y: auto;
    }
    #add-dialog Label {
        margin-top: 0;
    }
    #add-error {
        color: $error;
        margin-top: 0;
        min-height: 1;
    }
    #add-actions {
        margin-top: 1;
        height: 3;
        align-horizontal: right;
    }
    #add-actions Button {
        margin-left: 1;
    }
    """

    def __init__(self, store: CapabilityStore, repo_scope: str) -> None:
        super().__init__()
        self._store = store
        self._repo_scope = repo_scope

    def compose(self) -> ComposeResult:
        with Vertical(id="add-dialog"):
            yield Static("[bold]Add Capability from File[/bold]")
            yield Label("Markdown file or skill directory:")
            yield Input(placeholder="path/to/SKILL.md or skill-dir", id="add-path")
            yield Label("Type:")
            yield Select(_ADD_TYPE_OPTIONS, value="skill", id="add-type")
            yield Label("Scope:")
            yield Select(_ADD_SCOPE_OPTIONS, value="repo", id="add-scope")
            yield Static("", id="add-error")
            with Horizontal(id="add-actions"):
                yield Button("Cancel", id="add-cancel")
                yield Button("Import", variant="primary", id="add-submit")

    def on_mount(self) -> None:
        self.query_one("#add-path", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-cancel":
            self.dismiss(None)
        elif event.button.id == "add-submit":
            self._submit()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "add-path":
            self._submit()

    def _submit(self) -> None:
        err_widget = self.query_one("#add-error", Static)
        raw_path = self.query_one("#add-path", Input).value.strip()
        if not raw_path:
            err_widget.update("Enter a markdown file or skill directory path.")
            return

        path = Path(raw_path).expanduser()
        md_file = (path / "SKILL.md") if path.is_dir() else path
        if not md_file.is_file():
            err_widget.update(f"File not found: {md_file}")
            return

        try:
            raw = md_file.read_text(encoding="utf-8")
        except OSError as exc:
            err_widget.update(f"Failed to read file: {exc}")
            return

        meta, body = _parse_frontmatter(raw)
        name = str(meta.get("name") or (path.name if path.is_dir() else path.stem)).strip().lower()
        summary = _first_summary_line(meta, body, name)
        tags = (
            [str(t) for t in meta.get("tags", [])]
            if isinstance(meta.get("tags"), list)
            else []
        )
        cap_type = str(self.query_one("#add-type", Select).value)
        scope_choice = str(self.query_one("#add-scope", Select).value)
        resolved_scope = "global" if scope_choice == "global" else self._repo_scope

        try:
            node, _ = self._store.upsert_capability(
                name=name,
                cap_type=cap_type,
                scope=resolved_scope,
                summary=summary,
                body=body,
                tags=tags,
                origin="user",
            )
        except ValidationError as exc:
            err_widget.update(f"Validation error ({exc.code}): {exc.message}")
            return

        self.dismiss(node)


class ConfirmRemoveModal(ModalScreen[bool]):
    """Confirm deletion of a capability, surfacing mandatory incoming dependents."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    DEFAULT_CSS = """
    ConfirmRemoveModal {
        align: center middle;
    }
    #remove-dialog {
        width: 72;
        height: auto;
        padding: 1 2;
        border: thick $error;
        background: $surface;
    }
    #remove-deps {
        color: $warning;
        margin-top: 1;
    }
    #remove-error {
        color: $error;
        margin-top: 1;
        min-height: 1;
    }
    #remove-actions {
        margin-top: 1;
        height: auto;
        align-horizontal: right;
    }
    #remove-actions Button {
        margin-left: 1;
    }
    """

    def __init__(self, store: CapabilityStore, node: CapabilityNode) -> None:
        super().__init__()
        self._store = store
        self._node = node
        incoming = store.get_incoming_edges([node.id])
        self._mandatory_deps = [e for e in incoming if e.relation in DAG_CHECK_RELATIONS]

    def compose(self) -> ComposeResult:
        with Vertical(id="remove-dialog"):
            yield Static(f"[bold]Remove Capability[/bold]\n{self._node.id}")
            yield Static(f"Origin: {self._node.origin} | Scope: {self._node.scope}")
            if self._mandatory_deps:
                lines = [f"- {e.source_id} ({e.relation})" for e in self._mandatory_deps[:8]]
                extra = len(self._mandatory_deps) - len(lines)
                if extra > 0:
                    lines.append(f"... and {extra} more")
                yield Static(
                    "Required by:\n" + "\n".join(lines),
                    id="remove-deps",
                )
                yield Checkbox("Force delete despite dependents", id="remove-force")
            yield Static("", id="remove-error")
            with Horizontal(id="remove-actions"):
                yield Button("Cancel", id="remove-cancel")
                yield Button("Remove", variant="error", id="remove-confirm")

    def on_mount(self) -> None:
        self.query_one("#remove-cancel", Button).focus()

    def action_cancel(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "remove-cancel":
            self.dismiss(False)
        elif event.button.id == "remove-confirm":
            self._confirm()

    def _confirm(self) -> None:
        force = False
        force_boxes = self.query("#remove-force")
        if force_boxes:
            force = force_boxes.first(Checkbox).value
        try:
            removed = self._store.delete_capability(self._node.id, force=force)
        except ValidationError as exc:
            self.query_one("#remove-error", Static).update(f"Error ({exc.code}): {exc.message}")
            return
        self.dismiss(removed)


class CapabilityGraphApp(App[None]):
    """Interactive Textual browser for the Buddhi capability graph."""

    TITLE = "Buddhi Capability Graph"
    SUB_TITLE = "View, add (file import), and remove capabilities"

    BINDINGS = [
        Binding("/", "focus_search", "Search"),
        Binding("a", "add_capability", "Add"),
        Binding("d", "remove_capability", "Remove"),
        Binding("delete", "remove_capability", "Remove", show=False),
        Binding("v", "toggle_all", "Toggle All"),
        Binding("r", "refresh", "Refresh"),
        Binding("q", "quit", "Quit"),
    ]

    CSS = """
    #filter-bar {
        height: 3;
        padding: 0 1;
        align-vertical: middle;
        background: $panel;
    }
    #search-input {
        width: 2fr;
        margin-right: 1;
    }
    #type-filter {
        width: 18;
        margin-right: 1;
    }
    #scope-filter {
        width: 18;
        margin-right: 1;
    }
    #toggle-all {
        width: auto;
        min-width: 16;
    }
    #main-split {
        height: 1fr;
    }
    #cap-table {
        width: 55%;
        height: 1fr;
        border-right: solid $primary-darken-2;
    }
    #detail-pane {
        width: 45%;
        height: 1fr;
        padding: 1 2;
    }
    #detail-meta {
        margin-bottom: 1;
    }
    #detail-edges {
        margin-bottom: 1;
    }
    #status-bar {
        height: 1;
        padding: 0 1;
        background: $panel;
        color: $text-muted;
    }
    """

    def __init__(self, store: CapabilityStore, *, repo_scope: str) -> None:
        super().__init__()
        self._store = store
        self._repo_scope = repo_scope
        self._all_nodes: list[CapabilityNode] = []
        self._visible_nodes: list[CapabilityNode] = []
        self._node_by_id: dict[str, CapabilityNode] = {}
        self._selected_id: str | None = None
        self._show_all = False

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="filter-bar"):
            yield Input(placeholder="Filter by name, summary, or tag... (/)", id="search-input")
            yield Select(_TYPE_OPTIONS, value="all", id="type-filter")
            yield Select(_SCOPE_OPTIONS, value="all", id="scope-filter")
            yield Checkbox("Show all", value=False, id="toggle-all")
        with Horizontal(id="main-split"):
            yield DataTable(id="cap-table", cursor_type="row")
            with VerticalScroll(id="detail-pane"):
                yield Static("Select a capability to inspect.", id="detail-meta")
                yield Static("", id="detail-edges")
                yield Markdown("", id="detail-body")
        yield Static("", id="status-bar")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#cap-table", DataTable)
        table.add_columns("Type", "Name", "Scope", "Origin", "Tokens", "State")
        self._reload_from_store()
        table.focus()

    def _reload_from_store(self, *, select_id: str | None = None) -> None:
        if self._show_all:
            self._all_nodes = self._store.list_all(include_body=False)
        else:
            self._all_nodes = self._store.list_effective(
                repo_scope=self._repo_scope, include_body=False
            )
        self._node_by_id = {n.id: n for n in self._all_nodes}
        target_id = select_id if select_id is not None else self._selected_id
        self._apply_filters(select_id=target_id)

    def _apply_filters(self, *, select_id: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        type_val = str(self.query_one("#type-filter", Select).value)
        scope_val = str(self.query_one("#scope-filter", Select).value)

        filtered: list[CapabilityNode] = []
        for node in self._all_nodes:
            if type_val != "all" and node.type != type_val:
                continue
            if scope_val == "global" and node.scope != "global":
                continue
            if scope_val == "repo" and not node.scope.startswith("repo:"):
                continue
            if query:
                haystack = f"{node.id} {node.title} {node.summary} {' '.join(node.tags)}".lower()
                if query not in haystack:
                    continue
            filtered.append(node)

        self._visible_nodes = filtered
        table = self.query_one("#cap-table", DataTable)
        table.clear()
        select_row: int | None = None
        for idx, node in enumerate(filtered):
            scope_label = "global" if node.scope == "global" else node.scope
            state_label = "enabled" if node.enabled else "disabled"
            table.add_row(
                node.type,
                node.name,
                scope_label,
                node.origin,
                str(node.estimated_tokens),
                state_label,
                key=node.id,
            )
            if select_id and node.id == select_id:
                select_row = idx

        integrity = self._store.validate_integrity()
        mode_label = "all rows" if self._show_all else "effective"
        self.query_one("#status-bar", Static).update(
            f"Showing {len(filtered)}/{len(self._all_nodes)} ({mode_label}) | "
            f"DB: {integrity['capabilities']} caps, {integrity['edges']} edges, "
            f"{integrity['resources']} resources"
        )

        if filtered:
            row_idx = select_row if select_row is not None else 0
            table.move_cursor(row=row_idx)
            self._show_detail(filtered[row_idx].id)
        else:
            self._selected_id = None
            self.query_one("#detail-meta", Static).update("No capabilities match current filters.")
            self.query_one("#detail-edges", Static).update("")
            self.query_one("#detail-body", Markdown).update("")

    def _show_detail(self, cap_id: str) -> None:
        self._selected_id = cap_id
        if not self.is_running or (self.screen_stack and self.screen is not self.screen_stack[0]):
            return
        if not self.query("#detail-meta"):
            return
        node = self._store.get_by_id(cap_id)
        if node is None:
            self.query_one("#detail-meta", Static).update(f"Capability not found: {cap_id}")
            self.query_one("#detail-edges", Static).update("")
            self.query_one("#detail-body", Markdown).update("")
            return

        tags_str = ", ".join(node.tags) if node.tags else "(none)"
        state_str = "enabled" if node.enabled else "disabled"
        meta_lines = [
            f"[bold]{node.title}[/bold]  ({node.type})",
            f"ID: {node.id}",
            f"Scope: {node.scope} | Origin: {node.origin} | State: {state_str}",
            (
                f"Tokens: {node.estimated_tokens} | "
                f"Priority: {node.priority} | Version: {node.version}"
            ),
            f"Tags: {tags_str}",
            f"Summary: {node.summary}",
        ]
        self.query_one("#detail-meta", Static).update("\n".join(meta_lines))

        outgoing = self._store.get_outgoing_edges([node.id])
        incoming = self._store.get_incoming_edges([node.id])
        resources = self._store.list_resources(node.id, include_body=False)

        edge_sections: list[str] = []
        if outgoing:
            out_lines = [f"  -> [{e.relation}] {e.target_id}" for e in outgoing]
            edge_sections.append("[bold]Outgoing Edges[/bold]\n" + "\n".join(out_lines))
        if incoming:
            in_lines = [f"  <- [{e.relation}] {e.source_id}" for e in incoming]
            edge_sections.append("[bold]Incoming Dependents[/bold]\n" + "\n".join(in_lines))
        if resources:
            res_lines = [f"  - {r.rel_path} ({r.byte_size} B, {r.mime_type})" for r in resources]
            edge_sections.append("[bold]Resources[/bold]\n" + "\n".join(res_lines))

        self.query_one("#detail-edges", Static).update("\n\n".join(edge_sections))
        self.query_one("#detail-body", Markdown).update(node.body or "")

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.row_key and event.row_key.value is not None:
            self._show_detail(str(event.row_key.value))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key and event.row_key.value is not None:
            self._show_detail(str(event.row_key.value))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._apply_filters(select_id=self._selected_id)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id in {"type-filter", "scope-filter"}:
            self._apply_filters(select_id=self._selected_id)

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox.id == "toggle-all":
            self._show_all = event.value
            self._reload_from_store(select_id=self._selected_id)

    def action_focus_search(self) -> None:
        self.query_one("#search-input", Input).focus()

    def action_toggle_all(self) -> None:
        checkbox = self.query_one("#toggle-all", Checkbox)
        checkbox.value = not checkbox.value

    def action_refresh(self) -> None:
        self._reload_from_store(select_id=self._selected_id)

    def action_add_capability(self) -> None:
        def _on_close(node: CapabilityNode | None) -> None:
            if node is not None:
                self.notify(f"Added {node.id}")
                self._reload_from_store(select_id=node.id)

        self.push_screen(AddCapabilityModal(self._store, self._repo_scope), _on_close)

    def action_remove_capability(self) -> None:
        if not self._selected_id:
            self.notify("No capability selected.", severity="warning")
            return
        node = self._store.get_by_id(self._selected_id)
        if node is None:
            self._reload_from_store()
            return

        def _on_close(removed: bool | None) -> None:
            if removed:
                self.notify(f"Removed {node.id}")
                self._reload_from_store(select_id=None)

        self.push_screen(ConfirmRemoveModal(self._store, node), _on_close)


def run_capabilities_tui(store: CapabilityStore, *, repo_scope: str) -> None:
    """Launch the interactive Textual TUI for the capability graph."""
    CapabilityGraphApp(store=store, repo_scope=repo_scope).run()
