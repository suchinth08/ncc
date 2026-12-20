#!/usr/bin/env python3
"""ASH Trace mint — stdlib only.

Mints Trace/AC IDs from a Jira item, seeds the ledger, and (on --action approve)
writes a spec-approval token signed with HMAC-SHA256 under ASH_GATE_KEY.

The canonical signing form here MUST match ash-base/hooks/ash_core/signing.py so
the commit gate can verify tokens this action produces.

Pilot: HMAC (symmetric). Enterprise upgrades to asymmetric (Ed25519 / Sigstore).
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (s[:40] or "story")


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(payload: dict, key: str) -> str:
    mac = hmac.new(key.encode("utf-8"), canonical(payload), hashlib.sha256).digest()
    return base64.b64encode(mac).decode("ascii")


def write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")


def append_event(repo_root: str, trace: str, event: dict) -> None:
    """Append one canonical lifecycle event (see portal/EVENTS.md). The Trace
    Action is the writer of trace_minted / spec_approved."""
    directory = os.path.join(repo_root, ".ash", "events")
    os.makedirs(directory, exist_ok=True)
    event = dict(event)
    event.setdefault("ts", round(time.time(), 3))
    event.setdefault("trace", trace)
    with open(os.path.join(directory, f"{trace}.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, sort_keys=True) + "\n")


class JiraError(Exception):
    pass


def jira_base(url: str) -> str:
    """Reduce any Jira URL a person might paste (a board or browse link) to the
    site root, e.g. https://x.atlassian.net/jira/software/... -> https://x.atlassian.net"""
    m = re.match(r"^(https?://[^/\s]+)", (url or "").strip())
    if not m:
        raise JiraError("JIRA_URL is not set or not a URL (want https://<site>.atlassian.net)")
    return m.group(1)


def adf_text(node) -> str:
    """Flatten an Atlassian Document Format node to plain text, one block per line."""
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        if node.get("type") == "hardBreak":
            return "\n"
        inner = "".join(adf_text(c) for c in node.get("content", []))
        block = node.get("type") in ("paragraph", "listItem", "heading", "codeBlock")
        return inner + ("\n" if block else "")
    if isinstance(node, list):
        return "".join(adf_text(c) for c in node)
    return node if isinstance(node, str) else ""


_AC_LINE = re.compile(r"^\s*AC-\d+\s*[—–:\-]+\s*(.+?)\s*$")


def parse_acs(text: str) -> list:
    """Acceptance criteria are the lines shaped 'AC-01 — <text>' in the description."""
    return [m.group(1) for line in (text or "").splitlines()
            if (m := _AC_LINE.match(line))]


def fetch_jira(key: str, env=None, opener=None) -> dict:
    """Fetch a Jira issue and return {'summary', 'acceptance'}. Fails loudly if the
    issue does not exist or carries no acceptance criteria — never invents them."""
    env = os.environ if env is None else env
    base = jira_base(env.get("JIRA_URL", ""))
    email, token = env.get("JIRA_EMAIL", ""), env.get("JIRA_TOKEN", "")
    if not (email and token):
        raise JiraError("JIRA_EMAIL and JIRA_TOKEN must be set to use --from-jira")
    req = urllib.request.Request(
        f"{base}/rest/api/3/issue/{urllib.parse.quote(key)}?fields=summary,description",
        headers={"Accept": "application/json", "Authorization": "Basic " + base64.b64encode(
            f"{email}:{token}".encode("utf-8")).decode("ascii")},
    )
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as resp:
            issue = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise JiraError(f"Jira issue {key} does not exist (or you cannot see it)")
        raise JiraError(f"Jira returned HTTP {exc.code} for {key}")
    except urllib.error.URLError as exc:
        raise JiraError(f"cannot reach Jira: {exc.reason}")
    fields = issue.get("fields") or {}
    acs = parse_acs(adf_text(fields.get("description")))
    if not acs:
        raise JiraError(f"{key} has no acceptance criteria (expected lines like 'AC-01 — ...')")
    return {"summary": fields.get("summary", ""), "acceptance": acs}


def read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Mint an ASH trace + ledger (+ signed approval).")
    ap.add_argument("--jira-key", required=True, help="Jira issue key, e.g. KAN-12")
    ap.add_argument("--summary", default="", help="Story summary")
    ap.add_argument("--acceptance", default="[]", help="JSON list of acceptance-criteria texts")
    ap.add_argument("--from-jira", action="store_true",
                    help="fetch summary + acceptance criteria from Jira (needs JIRA_URL, "
                         "JIRA_EMAIL, JIRA_TOKEN); fails if the issue does not exist")
    ap.add_argument("--action", choices=["ready", "approve"], default="ready")
    ap.add_argument("--repo-root", default=".")
    args = ap.parse_args()

    key = args.jira_key.strip()
    summary = args.summary
    ac_texts_in = args.acceptance
    if args.from_jira:
        try:
            issue = fetch_jira(key)
        except JiraError as exc:
            print(f"ERROR: {exc}")
            return 2
        summary = issue["summary"]
        ac_texts_in = json.dumps(issue["acceptance"])
    try:
        ac_texts = json.loads(ac_texts_in or "[]")
        if not isinstance(ac_texts, list):
            ac_texts = []
    except json.JSONDecodeError:
        ac_texts = []
    acs = [{"id": f"{key}.AC-{i + 1:02d}", "text": str(t)} for i, t in enumerate(ac_texts)]

    ledger_path = os.path.join(args.repo_root, ".ash", "ledger", f"{key}.json")
    existing = read_json(ledger_path) if args.action == "approve" else None
    branch = f"ash/{key}/{slugify(summary)}"
    ledger = {
        "trace_id": key,
        "summary": summary,
        "status": "ready",
        "acceptance_criteria": acs,
        "branch": branch,
        "decisions": [],
        "updated": round(time.time(), 3),
    }
    if existing:
        # Approving must only change the status: never rewrite what was minted
        # (a bare `--action approve` used to overwrite the ACs with an empty list).
        for field in ("summary", "acceptance_criteria", "branch", "decisions"):
            if field in existing:
                ledger[field] = existing[field]
    elif args.action == "approve" and not acs:
        print(f"ERROR: refusing to approve {key}: no ledger found and no acceptance "
              "criteria supplied. Mint it first (--action ready, or --from-jira).")
        return 2

    if args.action == "approve":
        ledger["status"] = "spec_approved"
        secret = os.environ.get("ASH_GATE_KEY", "")
        payload = {"trace_id": key, "spec_approved": True, "ts": int(time.time())}
        token = {"payload": payload, "signature": sign(payload, secret) if secret else ""}
        if not secret:
            print("WARNING: ASH_GATE_KEY not set — writing UNSIGNED token (gate will reject).")
        write_json(os.path.join(args.repo_root, ".ash", "approval", f"{key}.json"), token)

    write_json(os.path.join(args.repo_root, ".ash", "ledger", f"{key}.json"), ledger)

    # mirror the state change onto the lifecycle event stream
    if args.action == "ready":
        append_event(args.repo_root, key, {"type": "trace_minted",
                     "summary": summary, "acs": acs})
    elif args.action == "approve":
        append_event(args.repo_root, key, {"type": "spec_approved"})

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"branch={branch}\n")
            fh.write(f"trace_id={key}\n")

    print(f"minted {key} ({args.action}); branch {branch}; {len(acs)} AC(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
