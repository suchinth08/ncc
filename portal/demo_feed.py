#!/usr/bin/env python3
"""Replay a realistic ASH lifecycle into a repo's .ash/ event stream.

Used by the portal's --demo mode so the Citizen Portal shows live action without
a full Claude Code session. The events are the *real* canonical vocabulary
(see portal/EVENTS.md); only the timing is simulated.

    python portal/demo_feed.py --repo <dir> [--speed 1.0] [--loop]
"""
import argparse
import json
import os
import time

TRACE = "KAN-12"
SUMMARY = "PV-2 — net pay equals gross minus deductions"
ACS = [
    {"id": "KAN-12.AC-01", "text": "Reject rows where net_pay != gross_pay - total_deductions"},
    {"id": "KAN-12.AC-02", "text": "Accept rows where net_pay == gross_pay - total_deductions"},
]


def _events_path(repo):
    d = os.path.join(repo, ".ash", "events")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{TRACE}.jsonl")


def _ledger_path(repo):
    d = os.path.join(repo, ".ash", "ledger")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{TRACE}.json")


def emit(repo, type, **fields):
    ev = {"ts": round(time.time(), 3), "trace": TRACE, "type": type}
    ev.update(fields)
    with open(_events_path(repo), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev, sort_keys=True) + "\n")
    return ev


def set_ledger(repo, **fields):
    path = _ledger_path(repo)
    led = {"trace_id": TRACE, "summary": SUMMARY, "acceptance_criteria": ACS,
           "branch": f"ash/{TRACE}/pv-2-net-pay", "decisions": []}
    if os.path.exists(path):
        try:
            led.update(json.load(open(path, encoding="utf-8")))
        except Exception:
            pass
    led.update(fields)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=2, sort_keys=True)


# (delay_seconds, callable) — the lifecycle, in order.
def _script(repo):
    return [
        (0.0, lambda: (set_ledger(repo, status="ready"),
                       emit(repo, "trace_minted", summary=SUMMARY, acs=ACS))),
        (0.9, lambda: emit(repo, "session_start", source="startup")),

        (0.8, lambda: emit(repo, "phase", name="plan", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="planner", status="start")),
        (1.3, lambda: emit(repo, "subagent", agent="planner", status="done",
                           note="2 ACs -> 1 task, test-first")),
        (0.4, lambda: emit(repo, "phase", name="plan", status="done")),

        (0.7, lambda: emit(repo, "phase", name="spec", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="spec-writer", status="start")),
        (1.4, lambda: emit(repo, "subagent", agent="spec-writer", status="done",
                           note="AC-01/AC-02 pinned to assertions")),
        (0.7, lambda: (set_ledger(repo, status="spec_approved"),
                       emit(repo, "spec_approved"))),
        (0.4, lambda: emit(repo, "phase", name="spec", status="done")),

        (0.8, lambda: emit(repo, "phase", name="test", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="test", status="start",
                           note="edit-scope: tests/** only")),
        (1.5, lambda: emit(repo, "test_run", kind="red", passed=1, failed=1, total=2,
                           duration_s=0.33)),
        (0.5, lambda: emit(repo, "note", text="RED proof: AC-01 test fails for the right reason")),
        (0.5, lambda: emit(repo, "subagent", agent="test", status="done")),
        (0.3, lambda: emit(repo, "phase", name="test", status="done")),

        (0.8, lambda: emit(repo, "phase", name="build", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="build", status="start",
                           note="edit-scope: src/** only")),
        (1.6, lambda: emit(repo, "test_run", kind="green", passed=7, failed=0, total=7,
                           duration_s=0.14)),
        (0.4, lambda: emit(repo, "coverage", ac_id="KAN-12.AC-01", covered=True)),
        (0.4, lambda: emit(repo, "coverage", ac_id="KAN-12.AC-02", covered=True)),
        (0.5, lambda: emit(repo, "subagent", agent="build", status="done")),
        (0.3, lambda: emit(repo, "phase", name="build", status="done")),

        (0.8, lambda: emit(repo, "phase", name="evaluate", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="evaluator", status="start")),
        (1.2, lambda: emit(repo, "test_run", kind="regression", passed=7, failed=0, total=7,
                           duration_s=0.15)),
        (1.0, lambda: emit(repo, "test_run", kind="mutation", passed=9, failed=0, total=9,
                           duration_s=2.1)),
        (0.5, lambda: emit(repo, "subagent", agent="evaluator", status="done",
                           note="mutation score 100% on changed lines")),
        (0.3, lambda: emit(repo, "phase", name="evaluate", status="done")),

        (0.7, lambda: emit(repo, "phase", name="review", status="start")),
        (0.6, lambda: emit(repo, "subagent", agent="ai-reviewer", status="start")),
        (1.3, lambda: emit(repo, "subagent", agent="ai-reviewer", status="done",
                           note="assists human review — does not satisfy it")),
        (0.3, lambda: emit(repo, "phase", name="review", status="done")),

        (0.8, lambda: emit(repo, "gate", action="commit", decision="pass",
                           reason="signed spec-approved token verified")),
        (0.6, lambda: (set_ledger(repo, status="committed"),
                       emit(repo, "commit", sha="492b51d",
                            message="feat(PV-2): reject net_pay != gross - deductions [KAN-12]"))),
    ]


def replay(repo, speed=1.0, loop=False):
    speed = max(0.05, float(speed))
    while True:
        # fresh stream each loop so the portal re-animates
        open(_events_path(repo), "w").close()
        set_ledger(repo, status="ready")
        for delay, step in _script(repo):
            time.sleep(delay / speed)
            try:
                step()
            except Exception as exc:  # never let the demo kill the server thread
                print(f"[demo_feed] step error: {exc}")
        if not loop:
            return
        time.sleep(6.0 / speed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    print(f"[demo_feed] replaying {TRACE} into {args.repo} (speed {args.speed}, loop={args.loop})")
    replay(args.repo, speed=args.speed, loop=args.loop)


if __name__ == "__main__":
    main()
