# Using ASH in another Claude Code environment

This guide checks out the **Agentic SDLC Harness (ASH)** and turns it on in a
different Claude Code environment — the marketplace plugins, the commit gate,
the Citizen Portal, and the in-editor pane mod — then points it at a real
project driven by Jira.

ASH is **git-only**: no cloud services, no bundler, no database. It runs
anywhere `git`, Python 3.11+, and Claude Code run.

---

## 0. What you get

| Piece | What it does | Where it lives |
|---|---|---|
| `ash-base` | SessionStart context loader, governance + TDD **PreToolUse gates**, lifecycle events, `/sdlc` blueprint | marketplace plugin |
| `ash-subagents` | the seven SDLC subagents (planner, spec-writer, test, build, evaluator, ai-reviewer, maintain) | marketplace plugin |
| `ash-sop-nongxp` | SOX/GDPR control baseline as path-scoped rules | marketplace plugin |
| **Citizen Portal** | web view of the lifecycle — stories, progress, gate, sandbox | `portal/` (stdlib Python) |
| **ASH pane mod** | the same lifecycle rendered *inside* Claude Code | `plugins/ash-mod/` (TSX hooks) |

The portal and the pane mod are **two renderers of one event stream** —
`.ash/events/<TRACE>.jsonl`. They show whatever the harness has written; they
never invent state.

---

## 1. Prerequisites

- **Claude Code** (CLI or desktop app).
- **git** and a project repo you own (ASH writes `.ash/` into it).
- **Python 3.11+** (for the portal and the signing scripts).
- Optional: **GitHub** branch protection on the project repo, if you want the
  gate of record (not just the local gate).

---

## 2. Install the harness from the marketplace

From any Claude Code session:

```powershell
claude plugin marketplace add suchinth08/ncc
```

```powershell
claude plugin install ash-base@ncc --scope project
```

```powershell
claude plugin install ash-subagents@ncc --scope project
```

```powershell
claude plugin install ash-sop-nongxp@ncc --scope project
```

`--scope project` records the plugins in the project's `.claude/settings.json`
so every contributor on the repo gets the same harness. Use `--scope user` to
enable them only for yourself.

> **Managed rollout:** for a fleet, skip the manual installs and deploy
> `managed-settings/managed-settings.json` to Claude Code's managed-settings
> path — it enables the marketplace + these plugins centrally. See
> [`managed-settings/README.md`](../managed-settings/README.md).

---

## 3. Set the gate signing key

The commit gate verifies an **HMAC-signed, spec-approved token**. The same
secret must be present in two places:

```powershell
# 1. generate a key
./scripts/gen-key.ps1          # or scripts/gen-key.sh on macOS/Linux
```

```powershell
# 2. the project repo's CI (the gate of record)
gh secret set ASH_GATE_KEY --body "<key>"
```

```powershell
# 3. your local session (so local signing/verification matches CI)
$env:ASH_GATE_KEY = "<key>"
```

Without `ASH_GATE_KEY`, the gate **fails closed** (it rejects the commit) —
that is the intended safe default, not a bug.

---

## 4. Run the Citizen Portal

The portal reads `.ash/` from whatever repo you point it at:

```powershell
python portal/server.py --repo C:/path/to/your/project --port 8787
```

Open **http://127.0.0.1:8787**. The side nav lists the project profile and
every story with an `.ash` ledger; click a story to see its lifecycle, gate,
and sandbox runs.

- `--demo` runs the built-in scripted lifecycle (no project needed) — useful
  for a walkthrough.
- The header shows a neutral ASH mark by default. To show your own logo
  locally, drop a `portal/static/assets/brand.png` — it is **git-ignored**, so
  it never ships in the public repo.

---

## 4b. Run the Admin Portal (manage config)

Where the Citizen Portal *reads* the event stream, the **Admin Portal** lets a
developer *manage* their project's config, connector references, and token/gate
status — behind a single admin login, with secrets kept out of git.

```powershell
$env:ASH_ADMIN_TOKEN = "<a strong admin credential>"
python portal/admin_server.py --repo C:/path/to/your/project --port 8790
```

Open **http://127.0.0.1:8790** and sign in. Localhost-only; fails closed with no
`ASH_ADMIN_TOKEN` set. It edits the git-tracked config (`.ash/project.json`,
`.ash/connectors.json`) — **you** commit it through the gate — and shows
token/credential **status only**, never a secret value. Secrets live in your env
or the git-ignored `.ash.local/`. Details in
[`../portal/ADMIN.md`](../portal/ADMIN.md).

---

## 5. Load the ASH pane mod (in-editor view)

The pane mod renders the lifecycle inside Claude Code itself. It is a TSX hooks
module, not a marketplace plugin, so you load it by directory:

```powershell
claude --plugin-dir C:/path/to/ncc/plugins/ash-mod
```

Or set `CLAUDE_CODE_PLUGIN_DIRS` to that path, or publish it to your org's
plugin library. Once loaded it reads the current project's `.ash` and draws the
same completed / active / pending progress model as the portal.

---

## 6. Point ASH at a live Jira use case — what to expect

**The renderer is identical.** The portal and the pane draw from
`.ash/events/<TRACE>.jsonl` regardless of whether those events came from the
demo script or from a real Claude Code run. So the *layout* you see in the demo
is exactly the layout you get on a live story.

**The content now fills from real activity, deterministically.** Every event
the demo shows is emitted by a hook or the Trace Action on a genuine run — no
reliance on the model remembering to log:

| Event | Emitted by | Trigger |
|---|---|---|
| `trace_minted`, `spec_approved` | Trace-mint GitHub Action | Jira "Ready" / PO approval |
| `session_start` | ash-base SessionStart hook | session opens on an `ash/<TRACE>/…` branch |
| `phase`, `subagent` | ash-base Task hooks | each subagent dispatch (start + done) |
| `test_run`, `coverage` | ash-base PostToolUse hook | each test Bash run (parses summary + AC ids) |
| `gate` | ash-base commit gate | commit/push — `pass` or `deny` |
| `commit` | ash-base PostToolUse hook | a successful `git commit` |

So a **live run looks the same as the demo**, and it **degrades gracefully**: a
story stopped at the approval gate shows the phases it reached and leaves the
rest pending, rather than breaking the view. The `/sdlc` skill drives the
subagents in order; the events emit themselves as it runs.

**Flow of a live story:**

1. Jira story moves to **Ready** → the Trace-mint Action mints the trace,
   seeds `.ash/ledger/<KEY>.json`, and emits `trace_minted`.
2. A contributor runs Claude Code on the project with ASH installed →
   `session_start` is emitted; the subagents do the plan → spec → test → build
   work.
3. On commit, the PreToolUse gate verifies the signed token → emits `gate`;
   the commit is allowed only if the signature checks out.
4. The portal (`--repo <project>`) and the pane mod render all of the above
   live.

To watch a live project, just point the portal at it:
`python portal/server.py --repo <project-path> --port 8787`.

---

## 7. Checkout for development

To hack on ASH itself rather than consume it:

```powershell
git clone https://github.com/suchinth08/ncc
cd ncc
python -m venv .venv ; . .venv/Scripts/Activate.ps1
```

- Portal is pure stdlib — no install step. `python portal/server.py --demo`.
- Validate the pane mod with `claude plugin validate plugins/ash-mod`.
- The event vocabulary both renderers consume is documented in
  [`portal/EVENTS.md`](../portal/EVENTS.md).
