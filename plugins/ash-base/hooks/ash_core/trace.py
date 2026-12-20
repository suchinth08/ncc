"""Trace-ID helpers. The branch convention is ash/<TRACE-ID>/<slug>,
e.g. ash/KAN-12/pv-1-ingest. TRACE-ID is the Jira issue key (KAN-12)."""
import os
import re
import subprocess

TRACE_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+")


def _is_project_root(path):
    return (os.path.isfile(os.path.join(path, ".ash", "project.json"))
            or os.path.isfile(os.path.join(path, "ash.project.yaml")))


def find_project_root(cwd=None):
    """Return the ASH project directory for a hook's working directory.

    Claude Code reports the folder the session was *started* in, which may be a
    parent of the repo (e.g. ~/work when the project is ~/work/payroll). Look at
    cwd and its ancestors first, then exactly one level down; if that does not
    identify a single project, fall back to cwd unchanged."""
    start = os.path.abspath(cwd or os.getcwd())
    d = start
    while True:
        if _is_project_root(d):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    try:
        kids = [os.path.join(start, n) for n in sorted(os.listdir(start))]
    except OSError:
        return start
    found = [k for k in kids if os.path.isdir(k) and _is_project_root(k)]
    return found[0] if len(found) == 1 else start


def current_branch(cwd=None):
    """Return the current git branch name, or '' on any failure."""
    try:
        out = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def trace_id_from_branch(branch):
    """Extract the Trace ID (Jira key) from a branch name, or '' if none."""
    if not branch:
        return ""
    for part in branch.split("/"):
        m = TRACE_RE.search(part)
        if m:
            return m.group(0)
    return ""
