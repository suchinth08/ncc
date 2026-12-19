"""ASH Admin Portal — Store-B (secrets) STATUS only.

Reports whether secrets exist and whether an approval token is validly signed,
as booleans/enums. It never returns, logs, or serializes a secret value. The
HMAC verify mirrors ash-base/.../signing.py so the status matches the gate.
Stdlib only."""
import base64
import hashlib
import hmac
import json
import os


def _canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sign(payload, key):
    key = key if isinstance(key, bytes) else str(key).encode("utf-8")
    return base64.b64encode(hmac.new(key, _canonical(payload), hashlib.sha256).digest()).decode("ascii")


def _verify(payload, signature, key):
    if not key or not signature:
        return False
    try:
        return hmac.compare_digest(_sign(payload, key), signature)
    except Exception:
        return False


def _gate_key():
    return os.environ.get("ASH_GATE_KEY", "").encode("utf-8")


def gate_key_present():
    """True if ASH_GATE_KEY is set in the environment."""
    return bool(os.environ.get("ASH_GATE_KEY"))


def credential_present(repo, name):
    """True if a connector credential `name` exists in the env or the local
    secret store (.ash.local/credentials.json). Never returns its value."""
    if os.environ.get(name):
        return True
    path = os.path.join(repo, ".ash.local", "credentials.json")
    try:
        with open(path, encoding="utf-8") as fh:
            creds = json.load(fh)
        return bool(creds.get(name))
    except (OSError, ValueError):
        return False


def token_status(repo, trace):
    """Status of the signed approval token for a trace — booleans only.
    signature_valid is None when no gate key is available to check it."""
    status = {"present": False, "spec_approved": False, "signature_valid": None}
    path = os.path.join(repo, ".ash", "approval", f"{trace}.json")
    try:
        with open(path, encoding="utf-8") as fh:
            token = json.load(fh)
    except (OSError, ValueError):
        return status
    status["present"] = True
    payload = token.get("payload") or {}
    status["spec_approved"] = bool(payload.get("spec_approved")) and payload.get("trace_id") == trace
    key = _gate_key()
    if key:
        status["signature_valid"] = _verify(payload, token.get("signature", ""), key)
    return status
