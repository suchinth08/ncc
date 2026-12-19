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


def main() -> int:
    ap = argparse.ArgumentParser(description="Mint an ASH trace + ledger (+ signed approval).")
    ap.add_argument("--jira-key", required=True, help="Jira issue key, e.g. KAN-12")
    ap.add_argument("--summary", default="", help="Story summary")
    ap.add_argument("--acceptance", default="[]", help="JSON list of acceptance-criteria texts")
    ap.add_argument("--action", choices=["ready", "approve"], default="ready")
    ap.add_argument("--repo-root", default=".")
    args = ap.parse_args()

    key = args.jira_key.strip()
    try:
        ac_texts = json.loads(args.acceptance or "[]")
        if not isinstance(ac_texts, list):
            ac_texts = []
    except json.JSONDecodeError:
        ac_texts = []
    acs = [{"id": f"{key}.AC-{i + 1:02d}", "text": str(t)} for i, t in enumerate(ac_texts)]

    branch = f"ash/{key}/{slugify(args.summary)}"
    ledger = {
        "trace_id": key,
        "summary": args.summary,
        "status": "ready",
        "acceptance_criteria": acs,
        "branch": branch,
        "decisions": [],
        "updated": round(time.time(), 3),
    }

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
                     "summary": args.summary, "acs": acs})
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
