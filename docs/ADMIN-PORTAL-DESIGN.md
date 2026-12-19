# ASH Admin Portal — design

**Status:** design (not yet approved for build) · **Date:** 2026-12-20
**Author:** suchinth08 · **Repo:** suchinth08/ncc (public)

A companion to the **Citizen Portal**. Where the Citizen Portal *reads* the
lifecycle event stream, the Admin Portal *manages the configuration* a project
runs on — the archetype manifest, the connector references, and (read-only) the
token/gate status — while keeping **secrets out of git**.

---

## 1. Intent & why

Today the things that govern an ASH project are hand-edited files and env vars:
`ash.project.yaml`, `.ash/project.json`, the `ASH_GATE_KEY`, the signed
`.ash/approval/<TRACE>.json` tokens, and connector details (Jira site/project,
GitHub repo). Editing them by hand is error-prone and undiscoverable, and it mixes
non-secret config with secrets. The Admin Portal gives a developer one safe,
validated place to manage their project's configuration — without ever putting a
secret into git.

**Why now:** the harness and the Citizen Portal exist; the missing surface is the
one that *writes* configuration. It is also the natural home, later, for a
governance console across many projects.

## 2. Users & phasing

- **Phase 1 — Developer self-serve (this design).** A developer runs the Admin
  Portal locally against *their* project repo, behind a single admin login, to
  edit the manifest, wire connector references, and see token/gate status.
- **Phase 2 — Governance console (future, out of scope here).** A platform/SDLC
  admin manages many archetypes and projects: register archetypes, set the
  SOP/control baseline, rotate keys, approve which connectors are allowed, with
  real roles and SSO. Phase 1 is built so Phase 2 extends it, not replaces it.

## 3. Goals / non-goals / anti-goals

**Goals**
- Edit and **validate** the git-tracked project config (`ash.project.yaml`,
  `.ash/project.json`) with a schema-aware form, not a raw text editor.
- Manage **connector references** (Jira site/project, GitHub owner/repo) — the
  non-secret parts — as config.
- Show **read-only status** for tokens, the gate key, and connector credentials
  (present? signed? approved? which trace?) — never the secret value.
- Keep the **zero-build** pilot profile: stdlib Python HTTP + vanilla HTML/CSS/JS,
  runs anywhere Python runs, GitHub-only, no cloud services.

**Non-goals (Phase 1)**
- No multi-project/admin-across-teams console (that is Phase 2).
- No approval issuance from the portal — PO spec-approval stays in Jira.
- No key *display*; no committing secrets; no auto-commit of config.

**Anti-goals (would make it a failure even if it "works")**
- A secret (gate key, API token, PAT, signed token) ever written to a git-tracked
  path, shown in the UI, or sent anywhere off the machine.
- Client-identifying data in the public repo (synthetic/sample data only).
- The portal becoming a second source of truth — git stays authoritative.

## 4. The spine: segregate config from secrets

Two stores, by design, with a hard line between them.

| | **Store A — Config** | **Store B — Secrets** |
|---|---|---|
| Examples | `ash.project.yaml`, `.ash/project.json`, connector *references* (Jira site/project, GitHub owner/repo) | `ASH_GATE_KEY`, `.ash/approval/<TRACE>.json` signed tokens, connector *credentials* (Jira API token, GitHub PAT) |
| Lives in | git-tracked files in the repo | **local only**, git-ignored, never pushed |
| Location | repo working tree | env vars + a git-ignored `.ash.local/` (new) |
| Portal can | **read + edit** (validated), then the developer commits | **read status only** (present/absent, signed/approved, expiry) — never the value |
| Leaves the machine | yes, via the developer's own `git push` (no secrets in it) | never |

The split follows the user's rule: **tokens/secrets are local to the developer
env and are not pushed to git; config goes through the normal git flow.** It also
matches what `.gitignore` already does (`.ash/approval/`, `.ash/events/`,
`gate.key` are ignored); Phase 1 adds a single explicit local store `.ash.local/`
(git-ignored) for connector credentials so there is one obvious safe place.

A connector is split across both stores: its **reference** (which Jira site, which
repo) is config; its **credential** (the token) is a secret. The portal edits the
reference and only shows whether the credential is present.

## 5. Auth model

**Single admin credential** gates the whole portal (Phase 1). A value the operator
sets out-of-band — `ASH_ADMIN_TOKEN` in the environment (or a git-ignored
`.ash.local/admin.json` holding only a salted hash) — is checked at a login screen;
a signed session cookie keeps the session. The portal **binds to 127.0.0.1 only**.
No user database, no cloud. The credential itself is a Store-B secret: never shown,
never committed.

Phase 2 replaces this with real roles (developer vs admin) + SSO; Phase 1's login
boundary is where that slots in.

## 6. Edit flow (git is the source of truth)

**Write-to-working-tree, developer commits** (chosen Option A):

1. The developer edits config in the portal; the portal **validates** against the
   archetype schema.
2. On save, the portal writes the file(s) in the **working tree** and shows a diff.
3. The developer commits through the **normal gated flow** (the ash-base commit
   gate still applies). The portal **never commits**, never pushes, and never
   touches a secret path.

So every config change is an ordinary, reviewable git change; nothing the portal
does bypasses the gate or branch protection.

## 7. Surfaces (Phase 1 screens)

Reuses the Semantic theme already in `portal/static/styles.css` (white cards,
`#FF6200` accent, Plus Jakarta Sans), so the two portals look like one product.

**(a) Project / archetype config** — a schema-aware form over `ash.project.yaml`
+ `.ash/project.json`: archetype, compliance_class, sop_pack, roles, edit_scope,
sandbox, provisioning (env_required, packages_from). Validate → write working tree
→ show diff → "commit in your terminal" hint.

**(b) Connectors** — Jira (site, project) and GitHub (owner, repo) *references*
edited as config; next to each, a **credential status** chip (present / missing)
read from Store B, with a one-line "set `JIRA_API_TOKEN` / `GITHUB_PAT` in your
env or `.ash.local/`" hint. The portal never reads back or shows the token.

**(c) Tokens & gate** — **read-only** status board: `ASH_GATE_KEY` present?, and
per trace: token present? signed? spec-approved? for which trace/branch? Links to
the CLI/Jira for the actual actions (`scripts/gen-key`, the Jira approval flow).

```
┌─ ASH Admin · Payroll Validation Service ───────────── [admin ▾] ─┐
│  Config | Connectors | Tokens & gate                              │
├───────────────────────────────────────────────────────────────────┤
│  CONNECTORS                                                        │
│  Jira    site [your-site.atlassian.net]   project [KAN]   ✎       │
│          credential  JIRA_API_TOKEN  ● present (local)            │
│  GitHub  owner/repo [suchinth08/ncc]                       ✎       │
│          credential  GITHUB_PAT      ○ missing  → set in env      │
│                                                                   │
│  [ Validate & save ]   (writes working tree · you commit)         │
└───────────────────────────────────────────────────────────────────┘
```

## 8. Architecture (zero-build, like the Citizen Portal)

- **Server:** extend `portal/` with `admin_server.py` (or an `--admin` mode) —
  stdlib `http.server`, localhost-only, same style as `server.py`. Routes:
  `GET /` (login→app), `POST /login`, `GET/POST /api/config`, `GET /api/status`
  (token/key/credential presence — booleans only), `GET /static/*`.
- **Config I/O:** a small `ash_config` module reads/writes Store A and validates
  against an archetype schema; it **refuses** to write anything under a secret
  path. A `secret_status` module reports presence/validity from Store B without
  returning values.
- **Front-end:** vanilla HTML/CSS/JS reusing the Semantic tokens; a thin form
  renderer driven by the schema.
- **Audit:** config saves can append a `note`/`config_change` event to the
  lifecycle stream (reuses `ash_core.events`), so the Citizen Portal timeline
  shows that config changed (no secret content).

## 9. Approaches considered

- **A. Extend the `portal/` server with an admin mode (chosen).** One codebase,
  one theme, one zero-build stack; the admin surface sits beside the citizen one
  and reuses `ash_core`. Least new surface area; natural Phase-2 growth.
- **B. A separate standalone admin app.** Cleaner isolation, but duplicates the
  server/theme/stack and drifts from the Citizen Portal. Rejected for the pilot.
- **C. CLI-only (no UI).** Lowest effort, but fails the "one safe, discoverable
  place" goal and does nothing for the Phase-2 console. Rejected.

## 10. Security model (Phase 1)

- Localhost bind only; single admin credential; signed session cookie.
- Store B is never serialized to the client as a value — only booleans/status.
- The config writer has an allow-list of writable paths (Store A) and a
  deny-list for secret paths (Store B, `.ash/approval/`, `.ash.local/`, `*.key`).
- `.ash.local/` added to `.gitignore`; a pre-write check refuses to save a file
  that git would track if it contains a secret-shaped value.
- Public-repo discipline unchanged: client-neutral, synthetic data only.

## 11. Enterprise upgrade path (Phase 2+, non-goals now)

Roles + SSO replace the single credential; a secret manager (Vault/cloud KMS)
backs Store B; asymmetric signing (Ed25519/Sigstore) replaces HMAC; the console
spans many projects/archetypes with approval workflows and an audit pipeline.
Store A/B segregation and the localhost admin boundary are the seams these slot into.

## 12. Open questions for the builder

- Exact archetype schema source for form validation — derive from
  `ash.project.yaml` + the blueprint skill's expected keys, or add a small
  `archetypes/<name>/schema.json`?
- `.ash.local/` layout for connector credentials vs. relying purely on env vars
  (proposal: support both; env wins).
- Whether config-change audit events belong on the per-trace stream or a separate
  `.ash/events/_config.jsonl`.
