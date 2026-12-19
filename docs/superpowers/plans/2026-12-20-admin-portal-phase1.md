# ASH Admin Portal — Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local, zero-build **Admin Portal** that lets a developer edit and validate their project's git-tracked config and see read-only token/gate status, behind a single admin login, without any secret ever reaching git.

**Architecture:** An `--admin` mode beside the Citizen Portal's stdlib HTTP server (`portal/`). Logic lives in small tested modules — `ash_config` (Store A config I/O + a path guard), `secret_status` (Store B status, booleans only), `admin_auth` (single credential + signed session) — with a vanilla HTML/CSS/JS front-end that reuses the Semantic theme. Config edits are written to the working tree; the developer commits through the existing gate.

**Tech Stack:** Python 3.11+ stdlib only (`http.server`, `json`, `hmac`, `hashlib`); vanilla HTML/CSS/JS; `pytest` for tests. No new runtime dependencies.

**Spec:** `docs/ADMIN-PORTAL-DESIGN.md`

## Global Constraints

- **Zero-build, stdlib only.** No new runtime deps. No PyYAML → Phase 1 edits **JSON** config stores (`.ash/project.json`, `.ash/connectors.json`); `ash.project.yaml` is shown read-only.
- **Secrets never cross the git line or the wire.** A secret value (gate key, signed token, connector credential, admin credential) is never written to a git-tracked path, never returned to the browser as a value, never displayed. Store B = env vars + git-ignored `.ash.local/`.
- **Localhost only.** The admin server binds `127.0.0.1`.
- **Fail closed.** No `ASH_ADMIN_TOKEN` set → the portal denies access, it does not open.
- **Atomic config writes.** Config is written temp-file-then-rename so a failure never corrupts a JSON file.
- **Public-repo discipline.** Client-neutral, secret-free, synthetic/sample data only.
- **Theme reuse.** Use the tokens in `portal/static/styles.css` (`#FF6200`, Plus Jakarta Sans).
- **Commits:** ASCII-only messages; author `suchinth08`; end each with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

## Review Focus

- **Path traversal / escape in the config writer** — `..`, absolute paths, symlinks, `.ash/../outside` must never write outside Store A. (Task 1, Task 2)
- **A secret-shaped value submitted as config** — a token/PAT/key pasted into a config field must be refused, not written to git-tracked JSON. (Task 2)
- **`/api/status` leaking a value** — status for the gate key, tokens, and connector credentials must be booleans/enums only, even when the secret is present. (Task 3)
- **Session forgery / expiry / no-admin-set** — a tampered or expired cookie is rejected; with no admin credential configured the server fails closed. (Task 4)
- **Partial/concurrent config write** — an interrupted write leaves the previous `.ash/project.json` intact (atomic rename). (Task 2)

---

### Task 1: Path guard + local secret store

**Files:**
- Create: `portal/ash_config.py` (classifier only, this task)
- Create: `portal/tests/conftest.py`, `portal/tests/test_ash_config_paths.py`
- Modify: `.gitignore` (add `.ash.local/`)

**Interfaces:**
- Produces: `CONFIG_FILES: set[str]` = `{".ash/project.json", ".ash/connectors.json"}`; `safe_join(repo: str, rel: str) -> str` (raises `ValueError` on escape); `is_config_path(repo, path) -> bool`; `is_secret_path(repo, path) -> bool` (true for `.ash/approval/**`, `.ash.local/**`, `.ash/events/**`, `*.key`, `*.pem`, `*.p12`, `*.pfx`, `gate.key`).

- [ ] **Step 1: Write the failing tests** — `safe_join` rejects `../x`, absolute paths, and `.ash/../secret`; `is_secret_path` true for `.ash.local/creds.json` and `gate.key`; `is_config_path` true only for the two CONFIG_FILES; a secret path is never a config path.
- [ ] **Step 2: Run tests, verify they fail** — `pytest portal/tests/test_ash_config_paths.py -v` → FAIL (module/functions missing).
- [ ] **Step 3: Implement** `safe_join`, `is_config_path`, `is_secret_path`, `CONFIG_FILES` in `portal/ash_config.py`; add `.ash.local/` to `.gitignore`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** (`feat(admin): config/secret path guard + local store`).

### Task 2: Config read/write (Store A) + audit event

**Files:**
- Modify: `portal/ash_config.py`
- Create: `portal/tests/test_ash_config_io.py`

**Interfaces:**
- Consumes: Task 1 (`safe_join`, `is_secret_path`, `CONFIG_FILES`).
- Produces: `read_config(repo) -> {"project": dict, "connectors": dict}`; `validate_config(payload) -> dict` (normalized; raises `ValueError`); `write_config(repo, payload) -> list[str]` (atomic temp+rename, returns written paths, refuses any secret path, appends a `config_change` event to `.ash/events/_config.jsonl` with file names only).

- [ ] **Step 1: Write the failing tests** — round-trip write→read of `project`+`connectors`; `validate_config` rejects a missing required key and a **secret-shaped value** (matches `[A-Za-z0-9_\-]{20,}` token / `ghp_…` / `ATATT…`) in any field; `write_config` never creates a file under a secret path; an interrupted write (monkeypatched `os.replace` raising) leaves the old file intact; a `config_change` event is appended with file names and no secret content.
- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement** `read_config`, `validate_config`, `write_config` (atomic write via `tempfile` + `os.replace`; event append via a small local `_append_event`).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** (`feat(admin): validated Store-A config read/write + audit`).

### Task 3: Secret status (Store B) — booleans only

**Files:**
- Create: `portal/secret_status.py`, `portal/tests/test_secret_status.py`

**Interfaces:**
- Produces: `gate_key_present() -> bool`; `credential_present(repo, name) -> bool` (env `name` or key in `.ash.local/credentials.json`); `token_status(repo, trace) -> {"present": bool, "spec_approved": bool, "signature_valid": bool|None}` (valid computed with stdlib `hmac` against `ASH_GATE_KEY`, mirroring `ash-base/.../signing.py`; `None` when no key). No function returns a secret value.

- [ ] **Step 1: Write the failing tests** — `gate_key_present` reflects the env var; `credential_present` finds an env var and a `.ash.local/credentials.json` key, false otherwise; `token_status` reports present/approved and `signature_valid` True for a correctly-signed token, False for a tampered one, `None` with no key; assert **no return value equals any secret string** (key, token signature, credential).
- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement** `secret_status.py` (read-only; constant-time compare; never serialize values).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** (`feat(admin): read-only Store-B status (no values)`).

### Task 4: Admin auth — single credential + signed session

**Files:**
- Create: `portal/admin_auth.py`, `portal/tests/test_admin_auth.py`

**Interfaces:**
- Produces: `admin_configured(repo) -> bool`; `check_credential(repo, provided: str) -> bool` (`hmac.compare_digest` against `ASH_ADMIN_TOKEN`); `issue_session(repo, ttl=3600) -> str` (base64 `{"exp":…}` + HMAC signature under the admin secret); `verify_session(repo, cookie: str) -> bool` (signature + expiry).

- [ ] **Step 1: Write the failing tests** — with no admin secret, `admin_configured` is False and `check_credential` returns False (fail closed); correct credential passes, wrong fails; `issue_session`→`verify_session` round-trips; a tampered cookie and an expired cookie both fail; the cookie contains no plaintext secret.
- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement** `admin_auth.py`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** (`feat(admin): single-credential login + signed session`).

### Task 5: Admin server (routes, auth gate, localhost)

**Files:**
- Create: `portal/admin_server.py`, `portal/tests/test_admin_server.py`
- Modify: `portal/server.py` (optional `--admin` dispatch) — or document `admin_server.py` as its own entrypoint.

**Interfaces:**
- Consumes: `ash_config`, `secret_status`, `admin_auth`.
- Produces: a `BaseHTTPRequestHandler` with routes — `GET /` (app or login), `POST /login` (sets session cookie), `GET /api/status` (auth), `GET /api/config` (auth), `POST /api/config` (auth, validates + writes), `GET /static/*`, `GET /healthz`. Binds `127.0.0.1`. Unauthed `/api/*` → 401.

- [ ] **Step 1: Write the failing tests** — drive the handler in-process (or a server on an ephemeral port): unauthenticated `GET /api/status` → 401; `POST /login` wrong creds → 401, right creds → 200 + cookie; with the cookie, `GET /api/status` → 200 JSON of booleans, `GET /api/config` → 200, `POST /api/config` with a valid body writes and returns the paths, with a secret-shaped body → 400 and no write; server bind address is `127.0.0.1`.
- [ ] **Step 2: Run tests, verify they fail.**
- [ ] **Step 3: Implement** `admin_server.py` (reuse `server.py` static-serving style).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** (`feat(admin): localhost admin server + routes`).

### Task 6: Front-end (login + Config / Connectors / Tokens)

**Files:**
- Create: `portal/static/admin.html`, `portal/static/admin.js`
- Modify: `portal/static/styles.css` (small admin-only additions; reuse tokens)

**Interfaces:**
- Consumes: `/login`, `/api/status`, `/api/config`.

- [ ] **Step 1: Build** the login screen and the three-tab app (Config form over `project`; Connectors with reference fields + credential status chips; read-only Tokens & gate board) against the APIs, reusing the Semantic theme.
- [ ] **Step 2: Verify in the browser** (preview workflow) — login works, config save shows the written paths + a "commit in your terminal" hint, status chips reflect `/api/status`, no secret value ever appears in the DOM or network payloads. Screenshot each tab.
- [ ] **Step 3: Fix** any issues found; re-verify.
- [ ] **Step 4: Commit** (`feat(admin): login + config/connectors/tokens UI`).

### Task 7: Docs + launch

**Files:**
- Modify: `docs/USING-ASH.md` (an "Admin Portal" section: run `python portal/admin_server.py --repo <project> --port 8790`, set `ASH_ADMIN_TOKEN`, the Store A/B split, "the portal never commits").
- Create: `portal/ADMIN.md` (short operator README).

- [ ] **Step 1:** Write the docs (run command, auth setup, the config/secret segregation, commit-it-yourself flow).
- [ ] **Step 2: Commit** (`docs(admin): admin portal usage`).

---

## Self-review

1. **Spec coverage** — Auth (single credential, localhost, fail-closed) → Task 4/5. Config/secret segregation (Store A editable+committed, Store B local read-only) → Tasks 1–3. Edit flow (write tree, dev commits, no auto-commit) → Task 2/5. Three surfaces → Task 6. Audit → Task 2. Zero-build → Global Constraints. Enterprise path → design doc §11 (non-goal here). Covered.
2. **Review Focus** — each of the five failure modes has a named test in Task 1/2/3/4. Covered.
3. **Type consistency** — `read_config`/`write_config` use `{"project","connectors"}` throughout; `token_status` keys fixed; `CONFIG_FILES` referenced by Tasks 1–2 and the server. Consistent.
4. **Proportion** — plan is design-led; steps give signatures + test assertions, not bodies. OK.

## Execution handoff

Review the plan. Two ways to run it:

- **Subagent-driven** — a fresh subagent implements each task and a fresh reviewer checks it before the next, then a whole-branch review. Most thorough; a fresh context per task.
- **Native** — I implement each task here, then one fresh whole-branch review at the end. Cheaper and faster; no per-task independent review.

**Recommendation: Native.** The tasks share tight interfaces (`ash_config` → `secret_status`/`server`) and the plan carries the design, so a single context implementing in order is efficient; the security-sensitive surface is covered by the Review Focus tests plus one end-of-branch review.
