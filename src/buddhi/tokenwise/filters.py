"""Deterministic TokenWise output filters and learned-rule evaluator."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from buddhi.tokenwise.store import LearnedRule

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
_ERROR_LINE_RE = re.compile(
    r"(?i)(\berror\b|\bfail(?:ed|ure|s)?\b|\btraceback\b|\bexception\b|"
    r"\bpanic:|\bfatal:|\bassert(?:ion)?\b|\bcollected\b.*\berror|"
    r"^\s*E\s+|^\s*FAILED\b|^\s*ERROR\b)"
)
_PROGRESS_RE = re.compile(
    r"(?i)(downloading|extracting|progress|\d+%\s*[|\[#=-]|━{2,}|█{2,}|\s\d+/\d+\s+\[)"
)


@dataclass(slots=True)
class FilterResult:
    text: str
    filter_name: str


def strip_ansi(text: str) -> str:
    """Strip ANSI escape sequences and collapse carriage-return progress overwrites."""
    if "\x1b" in text:
        text = _ANSI_RE.sub("", text)
    if "\r" in text:
        lines: list[str] = []
        for raw_line in text.split("\n"):
            if "\r" in raw_line:
                parts = [p for p in raw_line.split("\r") if p]
                lines.append(parts[-1] if parts else "")
            else:
                lines.append(raw_line)
        text = "\n".join(lines)
    return text


def is_error_line(line: str) -> bool:
    """Return True if a line looks like an error, failure, or traceback."""
    return bool(_ERROR_LINE_RE.search(line))


def extract_command_sig(command: str) -> str:
    """Normalize a shell command into a compact, stable signature."""
    cleaned = command.strip()
    if not cleaned:
        return ""
    # Split off chained commands, take the primary command segment
    for sep in ("&&", "||", ";", "|"):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0].strip()
    parts = cleaned.split()
    if not parts:
        return ""
    # Skip leading env assignments and wrappers like `uv run`, `npx`, `pnpm exec`
    idx = 0
    while idx < len(parts) and "=" in parts[idx] and not parts[idx].startswith("-"):
        idx += 1
    parts = parts[idx:]
    if not parts:
        return ""
    head = parts[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if head.endswith(".exe"):
        head = head[:-4]
    if head in {"uv", "pnpm", "npm", "npx", "poetry"} and len(parts) >= 2:
        sub = parts[1].lower()
        if sub in {"run", "exec", "dlx"} and len(parts) >= 3:
            return f"{head} {sub} {parts[2].lower()}"
        return f"{head} {sub}"
    if (
        head in {"git", "cargo", "go", "docker", "kubectl", "gh", "python", "python3"}
        and len(parts) >= 2
    ):
        sub = parts[1].lower()
        if not sub.startswith("-"):
            return f"{head} {sub}"
    return head


def collapse_duplicates(lines: list[str]) -> list[str]:
    """Collapse consecutive duplicate lines and redundant blank lines."""
    out: list[str] = []
    prev: str | None = None
    count = 0
    blank_run = 0
    for line in lines:
        if not line.strip():
            if prev is not None and count > 1:
                out.append(f"{prev} (x{count})")
            elif prev is not None:
                out.append(prev)
            prev = None
            count = 0
            blank_run += 1
            if blank_run == 1:
                out.append("")
            continue
        blank_run = 0
        if line == prev:
            count += 1
        else:
            if prev is not None:
                out.append(f"{prev} (x{count})" if count > 1 else prev)
            prev = line
            count = 1
    if prev is not None:
        out.append(f"{prev} (x{count})" if count > 1 else prev)
    return out


def _filter_git_status(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    if len(lines) <= 25:
        return "\n".join(lines)
    kept: list[str] = []
    counts: dict[str, int] = {}
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith(
            ("On branch", "Your branch", "Changes ", "Untracked ", "HEAD detached")
        ):
            kept.append(stripped)
        elif stripped.startswith(("modified:", "new file:", "deleted:", "renamed:", "both ")):
            label = stripped.split(":", 1)[0]
            counts[label] = counts.get(label, 0) + 1
            if counts[label] <= 10:
                kept.append("  " + stripped)
        elif len(kept) < 35:
            kept.append("  " + stripped)
        else:
            counts["other"] = counts.get("other", 0) + 1
    if any(v > 10 for v in counts.values()) or counts.get("other", 0) > 0:
        summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        kept.append(f"... [{len(lines)} lines summarized: {summary}]")
    return "\n".join(kept)


def _filter_git_diff(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= 80:
        return "\n".join(lines)
    out: list[str] = []
    ctx_run: list[str] = []
    for ln in lines:
        is_header = ln.startswith(("diff --git ", "index ", "--- ", "+++ ", "@@ "))
        is_change = ln.startswith(("+", "-")) and not is_header
        if is_header or is_change:
            if ctx_run:
                if len(ctx_run) <= 4:
                    out.extend(ctx_run)
                else:
                    out.append(ctx_run[0])
                    out.append(f"  ... ({len(ctx_run) - 2} unchanged context lines omitted)")
                    out.append(ctx_run[-1])
                ctx_run = []
            out.append(ln)
        else:
            ctx_run.append(ln)
    if ctx_run:
        if len(ctx_run) <= 2:
            out.extend(ctx_run)
        else:
            out.append(f"  ... ({len(ctx_run)} unchanged context lines omitted)")
    if len(out) > 220:
        omitted = len(out) - 200
        out = [*out[:140], f"... ({omitted} diff lines omitted; recall for full diff)", *out[-60:]]
    return "\n".join(out)


def _filter_git_log(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= 40:
        return "\n".join(lines)
    commits: list[str] = []
    cur_hash = ""
    cur_msg = ""
    for ln in lines:
        if ln.startswith("commit "):
            if cur_hash:
                commits.append(f"{cur_hash[:8]} {cur_msg}".strip())
            cur_hash = ln.split()[1] if len(ln.split()) > 1 else ""
            cur_msg = ""
        elif ln.startswith(("Author:", "Date:", "Merge:")):
            continue
        elif ln.strip() and not cur_msg:
            cur_msg = ln.strip()[:100]
    if cur_hash:
        commits.append(f"{cur_hash[:8]} {cur_msg}".strip())
    if len(commits) >= 3:
        shown = commits[:40]
        if len(commits) > 40:
            shown.append(f"... ({len(commits) - 40} older commits omitted)")
        return "\n".join(shown)
    return _head_tail_preserving_errors(lines, head=20, tail=20)


def _filter_tests(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= 45:
        return "\n".join(collapse_duplicates(lines))
    kept: list[str] = []
    passed_count = 0
    in_failure = False
    for ln in lines:
        if re.search(r"(\bPASSED\b|^\s*✓\s+|\bpassed\b\s+\()", ln) and not is_error_line(ln):
            passed_count += 1
            continue
        if re.match(r"^[.=sFxX]+$", ln.strip()) and len(ln.strip()) > 10:
            passed_count += ln.count(".")
            continue
        if re.search(r"(FAILURES|ERRORS|short test summary|FAILED |ERROR )", ln):
            in_failure = True
        if in_failure or is_error_line(ln):
            kept.append(ln)
        elif re.search(
            r"(test session starts|collected \d+|===.*===|\d+ passed|\d+ failed|\d+ error)", ln
        ):
            kept.append(ln)
    if passed_count > 0:
        kept.insert(0, f"[{passed_count} passing test entries collapsed]")
    if len(kept) > 180:
        return _head_tail_preserving_errors(kept, head=40, tail=80)
    return (
        "\n".join(collapse_duplicates(kept))
        if kept
        else _head_tail_preserving_errors(lines, 15, 25)
    )


def _filter_lint(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) <= 40:
        return "\n".join(lines)
    kept = [ln for ln in lines if is_error_line(ln) or re.search(r":\d+:\d+", ln) or "Found " in ln]
    if not kept:
        return _head_tail_preserving_errors(lines, head=15, tail=15)
    if len(kept) > 120:
        omitted = len(kept) - 100
        kept = [*kept[:60], f"... ({omitted} diagnostic lines omitted)", *kept[-40:]]
    return "\n".join(collapse_duplicates(kept))


def _compact_json_obj(obj: Any, depth: int = 0) -> Any:
    if depth >= 4:
        return "..."
    if isinstance(obj, list):
        if len(obj) > 5:
            sample = [_compact_json_obj(item, depth + 1) for item in obj[:3]]
            sample.append(f"... ({len(obj) - 3} more items)")
            return sample
        return [_compact_json_obj(item, depth + 1) for item in obj]
    if isinstance(obj, dict):
        items = list(obj.items())
        out = {k: _compact_json_obj(v, depth + 1) for k, v in items[:20]}
        if len(items) > 20:
            out["..."] = f"({len(items) - 20} more keys)"
        return out
    if isinstance(obj, str) and len(obj) > 240:
        return obj[:200] + f"... ({len(obj) - 200} chars)"
    return obj


def _try_filter_json(text: str) -> str | None:
    stripped = text.strip()
    if not stripped or stripped[0] not in "{[":
        return None
    if len(stripped) < 800:
        return None
    try:
        parsed = json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        return None
    compacted = _compact_json_obj(parsed)
    return json.dumps(compacted, indent=1, ensure_ascii=False)


def _filter_path_list(lines: list[str]) -> str:
    if len(lines) <= 40:
        return "\n".join(lines)
    head = lines[:20]
    tail = lines[-10:]
    return "\n".join([*head, f"... ({len(lines) - 30} more entries omitted)", *tail])


def _head_tail_preserving_errors(lines: list[str], head: int = 25, tail: int = 35) -> str:
    if len(lines) <= head + tail + 5:
        return "\n".join(lines)
    middle = lines[head : len(lines) - tail]
    error_lines = [ln for ln in middle if is_error_line(ln)]
    out: list[str] = list(lines[:head])
    omitted = len(middle) - len(error_lines)
    if error_lines:
        capped_errs = error_lines[:40]
        out.append(f"... ({omitted} non-error lines omitted; {len(error_lines)} error lines kept)")
        out.extend(capped_errs)
        if len(error_lines) > 40:
            out.append(f"... ({len(error_lines) - 40} additional error lines omitted)")
    else:
        out.append(f"... ({omitted} lines omitted)")
    out.extend(lines[-tail:])
    return "\n".join(out)


def apply_deterministic_filter(raw_text: str, command: str = "") -> FilterResult:
    """Apply ANSI cleanup + command-appropriate deterministic compression."""
    cleaned = strip_ansi(raw_text)
    sig = extract_command_sig(command)
    lines = cleaned.splitlines()

    if sig == "git status":
        return FilterResult(_filter_git_status(cleaned), "git-status")
    if sig == "git diff":
        return FilterResult(_filter_git_diff(cleaned), "git-diff")
    if sig == "git log":
        return FilterResult(_filter_git_log(cleaned), "git-log")
    if any(k in sig for k in ("pytest", "vitest", "jest", "test", "unittest")):
        return FilterResult(_filter_tests(cleaned), "test-runner")
    if any(k in sig for k in ("ruff", "mypy", "eslint", "tsc", "pyright", "flake8")):
        return FilterResult(_filter_lint(cleaned), "lint")
    if sig in {"ls", "dir", "find", "fd", "get-childitem"}:
        return FilterResult(_filter_path_list(lines), "path-list")

    json_compacted = _try_filter_json(cleaned)
    if json_compacted is not None and len(json_compacted) < len(cleaned) * 0.85:
        return FilterResult(json_compacted, "json-compact")

    # Remove noisy progress bar lines and collapse consecutive duplicates
    non_progress = [ln for ln in lines if is_error_line(ln) or not _PROGRESS_RE.search(ln)]
    deduped = collapse_duplicates(non_progress)
    if len(deduped) > 70:
        return FilterResult(_head_tail_preserving_errors(deduped, head=25, tail=35), "head-tail")
    return FilterResult("\n".join(deduped), "dedupe")


def apply_learned_rule(raw_text: str, rule: LearnedRule) -> str:
    """Apply a validated learned rule while always preserving error/failure lines."""
    cleaned = strip_ansi(raw_text)
    drop_res = [re.compile(p) for p in rule.drop_patterns if p]
    keep_res = [re.compile(p) for p in rule.keep_patterns if p]

    kept: list[str] = []
    for ln in cleaned.splitlines():
        if is_error_line(ln) or any(r.search(ln) for r in keep_res):
            kept.append(ln)
            continue
        if any(r.search(ln) for r in drop_res):
            continue
        kept.append(ln)

    deduped = collapse_duplicates(kept)
    if rule.head_lines > 0 or rule.tail_lines > 0:
        head = max(0, rule.head_lines)
        tail = max(0, rule.tail_lines)
        if len(deduped) > head + tail + 4:
            return _head_tail_preserving_errors(deduped, head=head, tail=tail)
    return "\n".join(deduped)
