"""Approval-token signing.

PILOT: HMAC-SHA256 with a shared key (env ASH_GATE_KEY). The GitHub Action
signs the approval token when the PO approves the spec in Jira; the commit
gate verifies it locally and offline. GitHub branch protection remains the
gate of record, so the local HMAC is a fast-fail convenience.

ENTERPRISE: replace with asymmetric signing (Ed25519 / Sigstore) so the
private key lives only in the signing service and the dev holds the public
key — making the token unforgeable even to the developer.
"""
import base64
import hashlib
import hmac
import json
import os


def _key(key=None):
    if key is not None:
        return key if isinstance(key, bytes) else key.encode("utf-8")
    return os.environ.get("ASH_GATE_KEY", "").encode("utf-8")


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(payload, key=None):
    mac = hmac.new(_key(key), canonical(payload), hashlib.sha256).digest()
    return base64.b64encode(mac).decode("ascii")


def verify(payload, signature, key=None):
    k = _key(key)
    if not k or not signature:
        return False
    try:
        return hmac.compare_digest(sign(payload, k), signature)
    except Exception:
        return False


def load_token(cwd, trace):
    """Load the signed approval token for a trace, or None."""
    path = os.path.join(cwd or os.getcwd(), ".ash", "approval", f"{trace}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None
