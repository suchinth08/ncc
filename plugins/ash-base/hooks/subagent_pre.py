#!/usr/bin/env python3
"""PreToolUse (Task) hook: when the orchestrator dispatches an ASH subagent,
emit the matching `subagent` + `phase` *start* events onto the lifecycle
stream. Deterministic — fires on the real Task dispatch, no model cooperation
needed. Never blocks (exit 0)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import events as E, trace as T  # noqa: E402


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cwd = T.find_project_root(data.get("cwd") or os.getcwd())
    tool_input = data.get("tool_input") or {}
    agent = E.agent_key(tool_input.get("subagent_type"))
    phase = E.phase_for_agent(agent)
    if not phase:
        sys.exit(0)  # not one of ours
    tid = T.trace_id_from_branch(T.current_branch(cwd))
    E.emit(cwd, tid, "subagent", agent=agent, status="start")
    E.emit(cwd, tid, "phase", name=phase, status="start")
    sys.exit(0)


if __name__ == "__main__":
    main()
