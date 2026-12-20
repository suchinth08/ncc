#!/usr/bin/env python3
"""ASH Admin Portal server (Phase 1) — localhost-only, zero-build stdlib.

Serves the admin UI and a tiny JSON API over Store-A config and Store-B status.
Every /api/* route requires a valid admin session; the server binds 127.0.0.1
only. Secrets are never returned — only config (Store A) and status booleans.

    python portal/admin_server.py --repo <project> --port 8790
    (set ASH_ADMIN_TOKEN first, or the portal denies access)
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import admin_auth  # noqa: E402
import ash_config  # noqa: E402
import secret_status  # noqa: E402

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
COOKIE = "ash_admin"
_CRED_FOR = {"jira": "JIRA_API_TOKEN", "github": "GITHUB_PAT"}
_CTYPE = {".js": "application/javascript", ".css": "text/css",
          ".html": "text/html; charset=utf-8", ".png": "image/png",
          ".svg": "image/svg+xml", ".ico": "image/x-icon"}


class AdminHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep the test/CI output clean
        pass

    @property
    def repo(self):
        return self.server.repo

    # -- helpers --------------------------------------------------------------
    def _send(self, code, body=b"", ctype="application/json", cookie=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if cookie is not None:
            self.send_header("Set-Cookie",
                             f"{COOKIE}={cookie}; HttpOnly; Path=/; SameSite=Strict")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, code, obj, cookie=None):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json", cookie)

    def _authed(self):
        token = ""
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                token = v
        return admin_auth.verify_session(self.repo, token)

    def _read_body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    def _serve_static(self, rel, ctype=None):
        safe = os.path.normpath(os.path.join(STATIC, rel))
        # trailing separator: 'portal/static' must not match a sibling like
        # 'portal/static_evil'. normpath already collapses '..' back into STATIC.
        if not (safe == STATIC or safe.startswith(STATIC + os.sep)) \
                or not os.path.isfile(safe):
            return self._json(404, {"error": "not found"})
        ctype = ctype or _CTYPE.get(os.path.splitext(safe)[1], "application/octet-stream")
        with open(safe, "rb") as fh:
            self._send(200, fh.read(), ctype)

    def _status(self):
        repo = self.repo
        traces = set()
        for sub in ("ledger", "approval"):
            d = os.path.join(repo, ".ash", sub)
            if os.path.isdir(d):
                traces.update(fn[:-5] for fn in os.listdir(d) if fn.endswith(".json"))
        tokens = {t: secret_status.token_status(repo, t) for t in sorted(traces)}
        creds = {}
        for connector in (ash_config.read_config(repo).get("connectors") or {}):
            name = _CRED_FOR.get(connector)
            if name:
                creds[name] = secret_status.credential_present(repo, name)
        return {"gate_key_present": secret_status.gate_key_present(),
                "admin_configured": admin_auth.admin_configured(repo),
                "tokens": tokens, "credentials": creds}

    # -- routes ---------------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            return self._json(200, {"ok": True})
        if path == "/":
            return self._serve_static("admin.html", "text/html; charset=utf-8")
        if path.startswith("/static/"):
            return self._serve_static(path[len("/static/"):])
        if path in ("/api/config", "/api/status"):
            if not self._authed():
                return self._json(401, {"error": "auth required"})
            if path == "/api/config":
                return self._json(200, ash_config.read_config(self.repo))
            return self._json(200, self._status())
        self._json(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/login":
            body = self._read_body()
            if admin_auth.check_credential(self.repo, body.get("password", "")):
                return self._json(200, {"ok": True}, cookie=admin_auth.issue_session(self.repo))
            return self._json(401, {"error": "invalid credentials"})
        if path == "/api/config":
            if not self._authed():
                return self._json(401, {"error": "auth required"})
            try:
                written = ash_config.write_config(self.repo, self._read_body())
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200, {"written": written})
        self._json(404, {"error": "not found"})


def make_server(repo, port=8790, host="127.0.0.1"):
    httpd = HTTPServer((host, port), AdminHandler)
    httpd.repo = os.path.abspath(repo)
    return httpd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--port", type=int, default=8790)
    args = ap.parse_args()
    httpd = make_server(args.repo, args.port)
    print(f"[admin] http://127.0.0.1:{args.port}  repo={httpd.repo}")
    if not admin_auth.admin_configured(httpd.repo):
        print("[admin] WARNING: ASH_ADMIN_TOKEN not set — the portal denies access (fail closed).")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
