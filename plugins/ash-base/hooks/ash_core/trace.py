"""Trace-ID helpers. The branch convention is ash/<TRACE-ID>/<slug>,
e.g. ash/KAN-12/pv-1-ingest. TRACE-ID is the Jira issue key (KAN-12)."""
import re
import subprocess

TRACE_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+")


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
