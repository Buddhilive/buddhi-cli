"""Optional tabbed Textual TUI for Buddhi DuckDB invocation metrics."""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import (
    DataTable,
    Footer,
    Header,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from buddhi.metrics.store import MetricsStore

_RANGE_OPTIONS: list[tuple[str, int]] = [
    ("Last 24h", 1),
    ("Last 7 days", 7),
    ("Last 30 days", 30),
    ("Last 90 days", 90),
    ("All time", 0),
]


def _bar(value: int, maximum: int, width: int = 24) -> str:
    if maximum <= 0 or value <= 0:
        return "·" * width
    filled = max(1, int(round((value / maximum) * width)))
    return "█" * filled + "░" * (width - filled)


class MetricsDashboardApp(App[None]):
    """Interactive tabbed Textual dashboard for Buddhi invocation metrics."""

    TITLE = "Buddhi Metrics"
    SUB_TITLE = "Capability graph, MCP tool & CLI analytics (DuckDB)"

    BINDINGS = [
        Binding("r", "refresh", "Refresh"),
        Binding("1", "tab_overview", "Overview"),
        Binding("2", "tab_caps", "Capabilities"),
        Binding("3", "tab_queries", "Queries"),
        Binding("4", "tab_tools", "Tools/CLI"),
        Binding("5", "tab_events", "Event Log"),
        Binding("q", "quit", "Quit"),
    ]

    CSS = """
    #filter-bar {
        height: 3;
        padding: 0 1;
        align-vertical: middle;
        background: $panel;
    }
    #range-filter {
        width: 22;
        margin-right: 1;
    }
    #repo-filter {
        width: 24;
        margin-right: 1;
    }
    #status-line {
        width: 1fr;
        color: $text-muted;
        padding-top: 1;
    }
    #kpi-grid {
        height: auto;
        padding: 1 1 0 1;
    }
    .kpi-card {
        width: 1fr;
        min-height: 4;
        border: round $primary-darken-2;
        padding: 0 1;
        margin-right: 1;
        background: $surface;
    }
    #trend-box {
        padding: 1 2;
        margin: 1;
        border: round $primary-darken-2;
        background: $surface;
    }
    #events-split {
        height: 1fr;
    }
    #events-table {
        width: 62%;
        height: 1fr;
        border-right: solid $primary-darken-2;
    }
    #event-detail {
        width: 38%;
        height: 1fr;
        padding: 1 2;
    }
    DataTable {
        height: 1fr;
    }
    """

    def __init__(
        self,
        store: MetricsStore,
        *,
        initial_days: int = 30,
        initial_repo: str = "all",
    ) -> None:
        super().__init__()
        self._store = store
        self._days = initial_days if initial_days in {0, 1, 7, 30, 90} else 30
        self._repo = initial_repo or "all"
        self._repo_options: list[tuple[str, str]] = [("All repos", "all")]

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="filter-bar"):
            yield Select(_RANGE_OPTIONS, value=self._days, id="range-filter")
            yield Select(self._repo_options, value="all", id="repo-filter")
            yield Static("", id="status-line")
        with TabbedContent(id="tabs"):
            with TabPane("Overview", id="tab-overview"):
                with VerticalScroll():
                    with Horizontal(id="kpi-grid"):
                        yield Static("", id="kpi-total", classes="kpi-card")
                        yield Static("", id="kpi-split", classes="kpi-card")
                        yield Static("", id="kpi-latency", classes="kpi-card")
                        yield Static("", id="kpi-tokens", classes="kpi-card")
                        yield Static("", id="kpi-caps", classes="kpi-card")
                    yield Static("", id="trend-box")
            with TabPane("Capabilities", id="tab-caps"):
                yield DataTable(id="caps-table", cursor_type="row")
            with TabPane("Queries / Gating", id="tab-queries"):
                yield DataTable(id="queries-table", cursor_type="row")
            with TabPane("Tools / CLI", id="tab-tools"):
                yield DataTable(id="tools-table", cursor_type="row")
            with TabPane("Event Log", id="tab-events"):
                with Horizontal(id="events-split"):
                    yield DataTable(id="events-table", cursor_type="row")
                    with VerticalScroll(id="event-detail"):
                        yield Static("Select an event to inspect details.", id="event-detail-text")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#caps-table", DataTable).add_columns(
            "Capability",
            "Type",
            "Scope",
            "Matched",
            "Loaded",
            "Dep",
            "Gated",
            "Mut",
            "Total",
            "Avg Score",
        )
        self.query_one("#queries-table", DataTable).add_columns(
            "Query", "Tool", "Runs", "Avg Hits", "Hit %", "Gated", "Avg ms", "Last Seen"
        )
        self.query_one("#tools-table", DataTable).add_columns(
            "Source", "Tool / Command", "Action", "Count", "Avg ms", "P95 ms", "Errors", "Tokens"
        )
        self.query_one("#events-table", DataTable).add_columns(
            "Time", "Source", "Tool / Command", "Action", "Hits", "Gated", "ms", "Status"
        )
        self._refresh_repo_options()
        self._reload()

    def _refresh_repo_options(self) -> None:
        repos = self._store.list_repos()
        options: list[tuple[str, str]] = [("All repos", "all")] + [(r, r) for r in repos]
        if options != self._repo_options:
            self._repo_options = options
            sel = self.query_one("#repo-filter", Select)
            sel.set_options(options)
            target = self._repo if any(v == self._repo for _, v in options) else "all"
            self._repo = target
            sel.value = target

    def _reload(self) -> None:
        days_arg = self._days if self._days > 0 else None
        repo_arg = self._repo if self._repo != "all" else None

        overview = self._store.query_overview(days=days_arg, repo_id=repo_arg)
        caps = self._store.query_top_capabilities(days=days_arg, repo_id=repo_arg)
        queries = self._store.query_queries(days=days_arg, repo_id=repo_arg)
        tools = self._store.query_tools_cli(days=days_arg, repo_id=repo_arg)
        events = self._store.query_recent_events(days=days_arg, repo_id=repo_arg)

        status = self._store.status()
        range_label = "all time" if self._days == 0 else f"last {self._days}d"
        self.query_one("#status-line", Static).update(
            f"Range: {range_label} | DB: {self._store.db_path.name} | "
            f"Spool: {status.get('spool_pending', 0)}"
        )

        # KPI cards
        self.query_one("#kpi-total", Static).update(
            f"[dim]Invocations[/dim]\n[bold]{overview['total_events']}[/bold]\n"
            f"[dim]{overview['error_events']} errors[/dim]"
        )
        self.query_one("#kpi-split", Static).update(
            f"[dim]MCP / CLI[/dim]\n"
            f"[bold]{overview['mcp_events']} / {overview['cli_events']}[/bold]\n"
            f"[dim]{overview['unique_repos']} repos[/dim]"
        )
        self.query_one("#kpi-latency", Static).update(
            f"[dim]Latency (ms)[/dim]\n[bold]avg {overview['avg_duration_ms']:.1f}[/bold]\n"
            f"[dim]p95 {overview['p95_duration_ms']:.1f}[/dim]"
        )
        self.query_one("#kpi-tokens", Static).update(
            f"[dim]Est. Tokens[/dim]\n[bold]{overview['total_tokens']:,}[/bold]\n"
            f"[dim]{overview['total_gated']} gated[/dim]"
        )
        self.query_one("#kpi-caps", Static).update(
            f"[dim]Unique Caps[/dim]\n[bold]{overview['unique_capabilities']}[/bold]\n"
            f"[dim]touched[/dim]"
        )

        # Trend bars
        trend = overview.get("daily_trend") or []
        if not trend:
            self.query_one("#trend-box", Static).update(
                "[bold]Daily Activity[/bold]\n[dim]No metric events recorded yet.[/dim]"
            )
        else:
            max_cnt = max(int(t["total"]) for t in trend)
            lines = ["[bold]Daily Activity (last 14 active days)[/bold]"]
            for t in trend:
                bar = _bar(int(t["total"]), max_cnt, width=28)
                lines.append(
                    f"{t['day']}  {bar}  {t['total']:>4}  "
                    f"[dim](mcp {t['mcp']}, cli {t['cli']})[/dim]"
                )
            self.query_one("#trend-box", Static).update("\n".join(lines))

        # Capabilities table
        caps_table = self.query_one("#caps-table", DataTable)
        caps_table.clear()
        for c in caps:
            caps_table.add_row(
                c["cap_name"],
                c["cap_type"],
                c["scope"] or "-",
                str(c["matched"]),
                str(c["loaded"]),
                str(c["dependency"]),
                str(c["gated"]),
                str(c["mutated"]),
                str(c["total"]),
                f"{c['avg_score']:.4f}",
                key=c["capability_id"],
            )

        # Queries table
        q_table = self.query_one("#queries-table", DataTable)
        q_table.clear()
        for q in queries:
            snippet = q["query_text"]
            if len(snippet) > 48:
                snippet = snippet[:45] + "..."
            q_table.add_row(
                snippet,
                q["tool_or_cmd"],
                str(q["runs"]),
                f"{q['avg_results']:.1f}",
                f"{q['hit_rate']:.1f}%",
                str(q["total_gated"]),
                f"{q['avg_ms']:.1f}",
                q["last_ts"][:19],
            )

        # Tools/CLI table
        t_table = self.query_one("#tools-table", DataTable)
        t_table.clear()
        for t in tools:
            t_table.add_row(
                t["source"],
                t["tool_or_cmd"],
                t["action"] or "-",
                str(t["count"]),
                f"{t['avg_ms']:.1f}",
                f"{t['p95_ms']:.1f}",
                str(t["errors"]),
                str(t["total_tokens"]),
            )

        # Events table
        e_table = self.query_one("#events-table", DataTable)
        e_table.clear()
        for ev in events:
            e_table.add_row(
                ev["ts"][:19],
                ev["source"],
                ev["tool_or_cmd"],
                ev["action"] or "-",
                str(ev["result_count"]),
                str(ev["gated_count"]),
                f"{ev['duration_ms']:.1f}",
                ev["status"],
                key=ev["event_id"],
            )
        if not events:
            self.query_one("#event-detail-text", Static).update("No events match current filters.")

    def _show_event_detail(self, event_id: str) -> None:
        detail = self._store.get_event_detail(event_id)
        if detail is None:
            self.query_one("#event-detail-text", Static).update("Event not found.")
            return
        lines = [
            f"[bold]{detail['tool_or_cmd']}[/bold] ({detail['source']})",
            f"Time: {detail['ts']}",
            f"Session: {detail['session_id']}",
            f"Repo: {detail['repo_id'] or '-'}",
            f"Phase: {detail['phase'] or '-'} | Action: {detail['action'] or '-'}",
            f"Status: {detail['status']} | Error: {detail['error_code'] or '-'}",
            (
                f"Duration: {detail['duration_ms']:.2f} ms | "
                f"Results: {detail['result_count']} | Gated: {detail['gated_count']} | "
                f"Tokens: {detail['est_tokens']}"
            ),
        ]
        if detail.get("query_text"):
            lines.append(f"\n[bold]Query[/bold]\n{detail['query_text']}")
        invs = detail.get("invocations") or []
        if invs:
            lines.append("\n[bold]Capabilities Touched[/bold]")
            for inv in invs:
                score_s = f" score={inv['score']:.4f}" if inv["score"] is not None else ""
                rank_s = f" #{inv['rank']}" if inv["rank"] is not None else ""
                lines.append(f"  - [{inv['role']}]{rank_s} {inv['capability_id']}{score_s}")
        if detail.get("metadata_json") and detail["metadata_json"] != "{}":
            lines.append(f"\n[bold]Metadata[/bold]\n{detail['metadata_json']}")
        self.query_one("#event-detail-text", Static).update("\n".join(lines))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "events-table" and event.row_key and event.row_key.value:
            self._show_event_detail(str(event.row_key.value))

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "range-filter" and isinstance(event.value, int):
            self._days = event.value
            self._reload()
        elif event.select.id == "repo-filter" and isinstance(event.value, str):
            self._repo = event.value
            self._reload()

    def action_refresh(self) -> None:
        self._refresh_repo_options()
        self._reload()

    def action_tab_overview(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-overview"

    def action_tab_caps(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-caps"

    def action_tab_queries(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-queries"

    def action_tab_tools(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-tools"

    def action_tab_events(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "tab-events"


def run_metrics_tui(
    store: MetricsStore,
    *,
    initial_days: int = 30,
    initial_repo: str = "all",
) -> None:
    """Launch the interactive Textual metrics dashboard."""
    MetricsDashboardApp(store=store, initial_days=initial_days, initial_repo=initial_repo).run()
