"""Per-trace phase memory: a bounded, scrubbed log of what each ASH phase concluded.

Written deterministically from the SubagentStop hook (no model cooperation), read
back by the SessionStart loader so a fresh session knows what already happened.
Entries are *not* PO-approved: they are the agents' own summaries.

Lives in .ash/memory/<TRACE>.md. Synthetic data only (SOX baseline S6): text is
scrubbed for tokens and e-mail addresses and capped before it is stored."""
import os
import re
import time

from ash_core import ledger as L

MAX_ENTRY_CHARS = 1500
_SCRUB = [
    (re.compile(r"(ghp_|github_pat_|gho_|ghs_)[A-Za-z0-9_]+"), "[token]"),
    (re.compile(r"ATAT[A-Za-z0-9_=\-]{8,}"), "[token]"),
    (re.compile(r"\b(sk|pk)-[A-Za-z0-9_\-]{16,}"), "[token]"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[id]"),
]


def memory_path(cwd, trace):
    return os.path.join(L.ash_dir(cwd), "memory", f"{trace or 'no-trace'}.md")


def scrub(text):
    out = text or ""
    for rx, repl in _SCRUB:
        out = rx.sub(repl, out)
    return out


def _clip(text, limit):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def append_phase(cwd, trace, agent, phase, text, ts=None):
    """Append one phase summary. Never raises (hook-safe). Returns True if written."""
    body = _clip(scrub(text), MAX_ENTRY_CHARS)
    if not body:
        return False
    try:
        path = memory_path(cwd, trace)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts or time.time()))
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"## {stamp} · {phase} ({agent})\n{body}\n\n")
        return True
    except Exception:
        return False


def read_entries(cwd, trace):
    """Entries as (heading, body) pairs, oldest first."""
    try:
        with open(memory_path(cwd, trace), "r", encoding="utf-8") as fh:
            raw = fh.read()
    except OSError:
        return []
    entries = []
    for chunk in re.split(r"(?m)^## ", raw):
        chunk = chunk.strip()
        if not chunk:
            continue
        head, _, body = chunk.partition("\n")
        entries.append((head.strip(), body.strip()))
    return entries


def tail(cwd, trace, n=3, max_chars=1800):
    """Last `n` entries, newest last, trimmed to `max_chars` in total."""
    picked = read_entries(cwd, trace)[-n:]
    per = max(200, max_chars // max(1, len(picked)))
    return [(h, _clip(b, per)) for h, b in picked]
