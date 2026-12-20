#!/usr/bin/env python3
"""SessionStart hook: derive the Trace ID from the git branch, load the
ledger, and inject a compact context pack via hookSpecificOutput. Stdlib only.
Everything else is pulled on demand by the subagent that needs it.

The pack is what a fresh session knows about the story: the ledger (story,
status, acceptance criteria, decisions), where each lifecycle phase stands, the
last test run, the recent phase notes captured by the SubagentStop hook, and
pointers to the spec, baseline and code map. `build_context` is also what
`reload_check.py` asserts against ("prove reload")."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import (trace as T, ledger as L, events as E,  # noqa: E402
                      status as S, memory as M, codemap as C)

MAX_CONTEXT_CHARS = 7000


def _pointers(cwd, tid):
    found = []
    for label, rel in (("spec", f"spec/{tid}.md"),
                       ("baseline", f".ash/baseline/{tid}.json"),
                       ("memory", f".ash/memory/{tid}.md")):
        if os.path.exists(os.path.join(cwd, rel)):
            found.append(f"{label}: {rel}")
    graph = C.read_summary(cwd)
    if graph:
        miss = graph.get("acs_without_tests") or []
        found.append(f"code map: .ash/graph.json ({graph.get('modules', 0)} modules, "
                     f"{graph.get('tests', 0)} tests"
                     + (f"; ACs without tests: {', '.join(miss)}" if miss else "") + ")")
    return found


def build_context(cwd, branch=None):
    """The context text for a session whose project root is `cwd`."""
    branch = T.current_branch(cwd) if branch is None else branch
    tid = T.trace_id_from_branch(branch)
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
        st = S.summarize(cwd, tid)
        if st["phases"]:
            lines.append("- phases: " + ", ".join(f"{p} {s}" for p, s in st["phases"]))
        if st["last_test_run"]:
            t = st["last_test_run"]
            lines.append(f"- last test run: {t.get('passed')} passed, {t.get('failed')} failed"
                         f" ({t.get('kind')})")
        lines.append(f"- spec approval token: {'present' if st['spec_approved'] else 'not recorded'}")
        if st["commit"]:
            lines.append(f"- last commit: {st['commit'].get('sha')} {st['commit'].get('message') or ''}".rstrip())
        pointers = _pointers(cwd, tid)
        if pointers:
            lines.append("- artifacts: " + "; ".join(pointers))
        notes = M.tail(cwd, tid)
        if notes:
            lines.append("- recent phase notes (auto-captured agent summaries, NOT PO-approved):")
            for head, body in notes:
                lines.append(f"  - {head}: {body}")
    elif tid:
        lines.append("- (no ledger entry yet for this trace — run /sdlc blueprint to plan)")
    else:
        lines.append("- (not on an ash/<TRACE-ID>/... branch — no item context loaded)")
    text = "\n".join(lines)
    if len(text) > MAX_CONTEXT_CHARS:
        text = text[: MAX_CONTEXT_CHARS - 1].rstrip() + "…"
    return text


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

    out = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": build_context(cwd, branch),
        }
    }
    print(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    main()
