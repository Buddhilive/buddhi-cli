"""Generic fuzzy modal picker for models, sessions, and themes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option


@dataclass(frozen=True)
class PickerItem:
    """Single selectable entry inside `PickerModal`."""

    value: str
    label: str
    detail: str = ""


class PickerModal(ModalScreen[str | None]):
    """Keyboard-first modal picker with live filtering."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, items: Sequence[PickerItem]) -> None:
        super().__init__()
        self._title = title
        self._all_items = list(items)
        self._filtered: list[PickerItem] = list(items)

    def compose(self) -> ComposeResult:
        with Vertical(id="picker-dialog"):
            yield Static(f"[bold]{self._title}[/]", markup=True)
            yield Input(placeholder="Filter...", id="picker-filter")
            yield OptionList(id="picker-options")

    def on_mount(self) -> None:
        self._render_items(self._all_items)
        self.query_one("#picker-filter", Input).focus()

    def _render_items(self, items: Sequence[PickerItem]) -> None:
        self._filtered = list(items)
        options = self.query_one("#picker-options", OptionList)
        options.clear_options()
        for item in self._filtered:
            text = f"{item.label}  —  {item.detail}" if item.detail else item.label
            options.add_option(Option(text, id=item.value))
        if self._filtered:
            options.highlighted = 0

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "picker-filter":
            return
        needle = event.value.strip().lower()
        if not needle:
            self._render_items(self._all_items)
            return
        matches = [
            item
            for item in self._all_items
            if needle in item.label.lower()
            or needle in item.value.lower()
            or needle in item.detail.lower()
        ]
        self._render_items(matches)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "picker-filter" and self._filtered:
            options = self.query_one("#picker-options", OptionList)
            idx = options.highlighted if options.highlighted is not None else 0
            if 0 <= idx < len(self._filtered):
                self.dismiss(self._filtered[idx].value)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "picker-options" and event.option.id is not None:
            self.dismiss(event.option.id)

    def action_cancel(self) -> None:
        self.dismiss(None)
