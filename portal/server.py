#!/usr/bin/env python3
"""ASH Citizen Portal — server.

Stdlib only (http.server + threading). Serves the portal UI and streams the
canonical ASH lifecycle event log (.ash/events/<TRACE>.jsonl) to the browser
over Server-Sent Events. No database, no cloud service — the git-based event
stream *is* the backend. This is the pilot profile.

Run:
    python portal/server.py --repo <path-to-repo-with-.ash> --port 8787
    python portal/server.py --demo        # seed + replay a demo lifecycle

Routes:
    GET /                -> the portal UI
    GET /static/<file>   -> static assets
    GET /api/state       -> JSON snapshot of all traces + events
    GET /events          -> SSE: 'snapshot' once, then 'append' per new event
    GET /healthz         -> ok
"""
import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")

REPO = os.environ.get("ASH_REPO", os.path.join(HERE, ".demo-repo"))
POLL_S = 0.4

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def ash_dir(repo):
    return os.path.join(repo, ".ash")


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _read_events(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
    except Exception:
        pass
    return out


def snapshot(repo):
    """Full current state: every trace's ledger + ordered event list."""
    base = ash_dir(repo)
    ledger_dir = os.path.join(base, "ledger")
    events_dir = os.path.join(base, "events")
    traces = {}
    if os.path.isdir(ledger_dir):
        for fn in os.listdir(ledger_dir):
            if fn.endswith(".json"):
                led = _read_json(os.path.join(ledger_dir, fn))
                if led:
                    traces.setdefault(led.get("trace_id", fn[:-5]), {})["ledger"] = led
    if os.path.isdir(events_dir):
        for fn in os.listdir(events_dir):
            if fn.endswith(".jsonl"):
                tid = fn[:-6]
                traces.setdefault(tid, {})["events"] = _read_events(os.path.join(events_dir, fn))
    for tid, t in traces.items():
        t.setdefault("ledger", {"trace_id": tid})
        t.setdefault("events", [])
        for ev in t["events"]:
            ev.setdefault("trace", tid)
    project = _read_json(os.path.join(base, "project.json")) or {}
    return {"generated_at": time.time(), "repo": os.path.abspath(repo),
            "project": project, "traces": traces}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code, body, ctype="text/plain; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._serve_file(os.path.join(STATIC, "index.html"))
        if path == "/healthz":
            return self._send(200, "ok")
        if path == "/api/state":
            return self._send(200, json.dumps(snapshot(self.server.repo)),
                              "application/json; charset=utf-8")
        if path == "/events":
            return self._sse()
        if path.startswith("/static/"):
            fn = os.path.normpath(path[len("/static/"):]).replace("\\", "/")
            if fn.startswith("..") or fn.startswith("/"):
                return self._send(403, "forbidden")
            return self._serve_file(os.path.join(STATIC, fn))
        return self._send(404, "not found")

    def _serve_file(self, full):
        if not os.path.isfile(full):
            return self._send(404, "not found")
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as fh:
            body = fh.read()
        return self._send(200, body, _MIME.get(ext, "application/octet-stream"),
                          {"Cache-Control": "no-cache"})

    def _sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        repo = self.server.repo

        def write(evt, data):
            try:
                self.wfile.write(f"event: {evt}\ndata: {json.dumps(data)}\n\n".encode("utf-8"))
                self.wfile.flush()
                return True
            except Exception:
                return False

        if not write("snapshot", snapshot(repo)):
            return
        # tail every event file for appended lines
        events_dir = os.path.join(ash_dir(repo), "events")
        offsets = {}
        if os.path.isdir(events_dir):
            for fn in os.listdir(events_dir):
                if fn.endswith(".jsonl"):
                    offsets[fn] = os.path.getsize(os.path.join(events_dir, fn))
        beat = 0
        while True:
            time.sleep(POLL_S)
            try:
                files = [f for f in os.listdir(events_dir) if f.endswith(".jsonl")] \
                    if os.path.isdir(events_dir) else []
            except Exception:
                files = []
            for fn in files:
                full = os.path.join(events_dir, fn)
                start = offsets.get(fn, 0)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue
                if size <= start:
                    offsets[fn] = size
                    continue
                with open(full, "r", encoding="utf-8") as fh:
                    fh.seek(start)
                    chunk = fh.read()
                cut = chunk.rfind("\n")
                if cut == -1:
                    continue
                offsets[fn] = start + len(chunk[:cut + 1].encode("utf-8"))
                tid = fn[:-6]
                for line in chunk[:cut].splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    ev.setdefault("trace", tid)
                    if not write("append", ev):
                        return
            beat += 1
            if beat % 25 == 0 and not write("ping", {"t": time.time()}):
                return


def _maybe_demo(repo):
    import demo_feed  # local module
    demo_feed.replay(
        repo,
        speed=float(os.environ.get("ASH_DEMO_SPEED", "1.0")),
        loop=os.environ.get("ASH_DEMO_LOOP", "1") != "0",
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=REPO, help="repo dir containing .ash/")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8787")))
    ap.add_argument("--demo", action="store_true", help="seed + replay a demo lifecycle")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    os.makedirs(os.path.join(ash_dir(repo), "events"), exist_ok=True)
    os.makedirs(os.path.join(ash_dir(repo), "ledger"), exist_ok=True)

    if args.demo:
        import sys
        sys.path.insert(0, HERE)
        threading.Thread(target=_maybe_demo, args=(repo,), daemon=True).start()

    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    httpd.repo = repo
    print(f"ASH Citizen Portal  http://127.0.0.1:{args.port}  (repo: {repo})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
