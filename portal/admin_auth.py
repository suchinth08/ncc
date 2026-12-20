"""ASH Admin Portal — single-credential login + signed session (Phase 1).

The admin credential is a Store-B secret: `ASH_ADMIN_TOKEN` in the environment.
It gates the whole portal and is the HMAC key for session cookies. With no
credential configured the portal fails closed (no access). The credential is
never written to git, returned to the client, or placed inside a cookie.

Phase 2 replaces this with real roles + SSO. Stdlib only."""
import base64
import hashlib
import hmac
import json
import os
import time


def _admin_secret():
    return os.environ.get("ASH_ADMIN_TOKEN", "")


def admin_configured(repo):
    """True if an admin credential is configured (ASH_ADMIN_TOKEN set)."""
    return bool(_admin_secret())


def check_credential(repo, provided):
    """Constant-time check of a login attempt. False if no admin is configured.

    Operands are encoded to bytes first: hmac.compare_digest rejects str that
    contains non-ASCII, so a non-ASCII password would otherwise raise (a 500,
    and a non-ASCII ASH_ADMIN_TOKEN would lock the admin out permanently)."""
    secret = _admin_secret()
    if not secret or not provided:
        return False
    return hmac.compare_digest(secret.encode("utf-8"), provided.encode("utf-8"))


def _sig(body, secret):
    mac = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode("ascii")


def issue_session(repo, ttl=3600):
    """Return a signed session cookie carrying only an expiry. Empty if no
    admin is configured."""
    secret = _admin_secret()
    if not secret:
        return ""
    body = base64.urlsafe_b64encode(
        json.dumps({"exp": int(time.time()) + int(ttl)}, sort_keys=True).encode("utf-8")
    ).decode("ascii")
    return f"{body}.{_sig(body, secret)}"


def verify_session(repo, cookie):
    """True if the cookie is validly signed by the configured admin and unexpired."""
    secret = _admin_secret()
    if not secret or not cookie or "." not in cookie:
        return False
    body, _, sig = cookie.partition(".")
    if not hmac.compare_digest(_sig(body, secret), sig):
        return False
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
    except Exception:
        return False
    return int(payload.get("exp", 0)) > int(time.time())
