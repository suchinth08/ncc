#!/usr/bin/env python3
"""PostToolUse hook: append a lean lifecycle event (tool name + session) to
the event stream. This is the single feed the control tower and the live
portal/mod visualization read. No payloads, no PII."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import trace as T, ledger as L  # noqa: E402


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cwd = data.get("cwd") or os.getcwd()
    tid = T.trace_id_from_branch(T.current_branch(cwd))
    event = {
        "type": "tool_use",
        "tool": data.get("tool_name", ""),
        "session": data.get("session_id", ""),
        "role": os.environ.get("ASH_ROLE", ""),
    }
    try:
        L.append_event(cwd, tid, event)
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
