#!/usr/bin/env python3
"""PreToolUse (Bash) commit gate. Blocks `git commit`, `git push`, and
`gh pr create` unless a signed, spec-approved token exists for the branch's
Trace ID. Fails closed. GitHub branch protection remains the gate of record.
Blocks via exit code 2 + stderr (the model sees the reason)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import trace as T, signing as S, events as E  # noqa: E402

GATED = re.compile(r"\bgit\s+(commit|push)\b|\bgh\s+pr\s+create\b")

# set once the trace is known, so deny()/allow() can attribute the gate event
_CTX = {"cwd": None, "tid": ""}


def deny(reason):
    if _CTX["tid"]:
        E.emit(_CTX["cwd"], _CTX["tid"], "gate", action="commit",
               decision="deny", reason=reason)
    sys.stderr.write("⛔ " + reason + "\n")
    sys.exit(2)


def allow():
    sys.exit(0)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        allow()
    command = (data.get("tool_input") or {}).get("command", "") or ""
    if not GATED.search(command):
        allow()

    cwd = T.find_project_root(data.get("cwd") or os.getcwd())
    tid = T.trace_id_from_branch(T.current_branch(cwd))
    _CTX["cwd"], _CTX["tid"] = cwd, tid
    if not tid:
        deny("ASH gate: no Trace ID on this branch. Commits must be on an "
             "ash/<TRACE-ID>/... branch minted from the Jira story.")

    token = S.load_token(cwd, tid)
    if not token or "payload" not in token or "signature" not in token:
        deny(f"ASH gate: no signed approval token for {tid}. The spec must be "
             f"PO-approved in Jira before commit/push.")

    payload = token["payload"]
    if payload.get("trace_id") != tid or not payload.get("spec_approved"):
        deny(f"ASH gate: approval token for {tid} is not spec-approved.")

    if not S.verify(payload, token["signature"]):
        deny(f"ASH gate: approval token signature invalid for {tid} "
             f"(tampered, or ASH_GATE_KEY not set/incorrect).")

    E.emit(cwd, tid, "gate", action="commit", decision="pass",
           reason="signed spec-approved token verified")
    allow()


if __name__ == "__main__":
    main()
