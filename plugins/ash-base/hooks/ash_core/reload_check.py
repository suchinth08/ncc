"""Prove reload: a fresh session rehydrates this story's context.

    python reload_check.py --repo <project-or-parent-folder>

Builds the exact context the SessionStart hook would inject for a brand-new
session and asserts it carries what is on disk: story, status, every acceptance
criterion, phase status, last test run, approval, phase notes, spec/baseline and
code-map pointers. Exit 0 = rehydrates, 1 = something recorded would be lost.
The `maintain` agent calls this; it is the check behind "prove reload"."""
import argparse
import os
import sys

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOOKS)
from ash_core import (trace as T, ledger as L, status as S,  # noqa: E402
                      memory as M, codemap as C)
import sessionstart_loader as LOADER  # noqa: E402


def check(repo):
    """Return (ok, missing, context, trace_id)."""
    root = T.find_project_root(repo)
    branch = T.current_branch(root)
    tid = T.trace_id_from_branch(branch)
    if not tid:
        return False, [f"no Trace ID on branch {branch!r} in {root}"], "", ""
    ctx = LOADER.build_context(root, branch)
    missing = []

    def need(label, needle):
        if needle and needle not in ctx:
            missing.append(label)

    led = L.read_ledger(root, tid)
    if not led:
        return False, [f"no ledger for {tid}"], ctx, tid
    need("trace id", tid)
    need("story summary", led.get("summary"))
    need("status", f"status: {led.get('status')}" if led.get("status") else "")
    for ac in led.get("acceptance_criteria") or []:
        need(f"acceptance criterion {ac.get('id')}", ac.get("id"))

    st = S.summarize(root, tid)
    for phase, _ in st["phases"]:
        need(f"phase '{phase}' status", phase)
    if st["last_test_run"]:
        need("last test run", "last test run:")
    if st["spec_approved"]:
        need("spec approval", "spec approval token: present")
    if M.read_entries(root, tid):
        need("recent phase notes", "recent phase notes")
    if os.path.exists(os.path.join(root, "spec", f"{tid}.md")):
        need("spec pointer", f"spec/{tid}.md")
    if os.path.exists(os.path.join(root, ".ash", "baseline", f"{tid}.json")):
        need("baseline pointer", f".ash/baseline/{tid}.json")
    if C.read_summary(root):
        need("code map pointer", ".ash/graph.json")
    return (not missing), missing, ctx, tid


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prove a fresh session rehydrates the story.")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--show", action="store_true", help="print the rehydrated context")
    args = ap.parse_args(argv)
    ok, missing, ctx, tid = check(args.repo)
    if args.show:
        print(ctx)
        print()
    if ok:
        print(f"PASS: a fresh session rehydrates {tid} ({len(ctx)} chars of context)")
        return 0
    print("FAIL: a fresh session would lose:")
    for m in missing:
        print(f"  - {m}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
