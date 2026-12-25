#!/usr/bin/env python3
"""TokenWise PostToolUse & Stop lifecycle hook for Google Antigravity.

Trims verbose tool outputs via deterministic filters, learned rules, and optional
Gemma 4 (warm `litert-lm serve`), tracks repeat file reads, records token savings
metrics, and runs lightweight self-evolution on Stop. Always fail-open (exits 0).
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

        from buddhi.tokenwise.engine import handle_post_tool_use, handle_stop_hook

        event_name = str(payload.get("hookEventName") or "").strip()
        if event_name == "Stop":
            response = handle_stop_hook(payload, repo_root=_repo_root)
        else:
            response = handle_post_tool_use(payload, repo_root=_repo_root)
        print(json.dumps(response))
    except Exception:  # noqa: BLE001 - strict fail-open
        print(json.dumps({}))


if __name__ == "__main__":
    main()
