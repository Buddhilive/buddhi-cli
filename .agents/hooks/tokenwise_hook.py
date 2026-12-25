#!/usr/bin/env python3
"""TokenWise PreToolUse, PostToolUse & Stop lifecycle hook for Google Antigravity.

- PreToolUse: wraps `run_command` via `overwrite` so output is compressed inside
  the sandbox and saved to `.buddhi/tokenwise.db`; records `terminal-runner` starts.
- PostToolUse: reads wrapped run metadata on host to run optional Gemma 4 via
  `127.0.0.1:9379` (single-instance lazy spawn) and mirror all metrics to DuckDB.
- Stop: runs lightweight self-evolution. Always fail-open (exits 0).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_repo_root = Path(__file__).resolve().parent.parent.parent
_src_dir = _repo_root / "src"
if _src_dir.is_dir() and str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))


def main() -> None:
    try:
        raw_input = sys.stdin.read()
        if not raw_input.strip():
            print(json.dumps({}))
            return

        payload = json.loads(raw_input)
        if not isinstance(payload, dict):
            print(json.dumps({}))
            return

        from buddhi.tokenwise.engine import (
            handle_post_tool_use,
            handle_pre_tool_use,
            handle_stop_hook,
        )

        event_name = str(payload.get("hookEventName") or "").strip()
        if event_name == "PreToolUse":
            response = handle_pre_tool_use(payload, repo_root=_repo_root)
        elif event_name == "Stop":
            response = handle_stop_hook(payload, repo_root=_repo_root)
        else:
            response = handle_post_tool_use(payload, repo_root=_repo_root)
        print(json.dumps(response))
    except Exception:  # noqa: BLE001 - strict fail-open
        print(json.dumps({}))


if __name__ == "__main__":
    main()
