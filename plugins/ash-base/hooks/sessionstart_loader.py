#!/usr/bin/env python3
"""SessionStart hook: derive the Trace ID from the git branch, load the
ledger, and inject a compact context pack via hookSpecificOutput. Stdlib only.
Everything else is pulled on demand by the subagent that needs it."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import trace as T, ledger as L, events as E  # noqa: E402


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    cwd = T.find_project_root(data.get("cwd") or os.getcwd())
    branch = T.current_branch(cwd)
    tid = T.trace_id_from_branch(branch)

    # mark that a governed session hydrated this trace (lifecycle stream)
    if tid:
        E.emit(cwd, tid, "session_start", source=data.get("source", "startup"))

    lines = ["# ASH context", f"- branch: {branch or '(none)'}", f"- trace: {tid or '(none)'}"]
    led = L.read_ledger(cwd, tid) if tid else None
    if led:
        if led.get("summary"):
            lines.append(f"- story: {led['summary']}")
        if led.get("status"):
            lines.append(f"- status: {led['status']}")
        acs = led.get("acceptance_criteria") or []
        if acs:
            lines.append(f"- acceptance criteria ({len(acs)}):")
            for ac in acs:
                lines.append(f"  - {ac.get('id', '?')}: {ac.get('text', '')}")
        decisions = led.get("decisions") or []
        if decisions:
            lines.append("- recent decisions: " + "; ".join(str(d) for d in decisions[-5:]))
    elif tid:
        lines.append("- (no ledger entry yet for this trace — run /sdlc blueprint to plan)")
    else:
        lines.append("- (not on an ash/<TRACE-ID>/... branch — no item context loaded)")

    out = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(lines),
        }
    }
    print(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    main()
