"""TokenWise-inspired token saving and self-evolving context engine for BuddhiAI CLI."""

from buddhi.tokenwise.engine import handle_post_tool_use, handle_stop_hook
from buddhi.tokenwise.evolve import disable_rule, evolve_rules, list_rules, rollback_rule
from buddhi.tokenwise.filters import apply_deterministic_filter, extract_command_sig
from buddhi.tokenwise.report import build_report_data, format_savings_card, render_report_text
from buddhi.tokenwise.store import TokenWiseStore
from buddhi.tokenwise.tokens import count_tokens, estimator_name

__all__ = [
    "TokenWiseStore",
    "apply_deterministic_filter",
    "build_report_data",
    "count_tokens",
    "disable_rule",
    "estimator_name",
    "evolve_rules",
    "extract_command_sig",
    "format_savings_card",
    "handle_post_tool_use",
    "handle_stop_hook",
    "list_rules",
    "render_report_text",
    "rollback_rule",
]
