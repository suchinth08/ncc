# ASH Admin Portal (Phase 1 — developer self-serve)

A local, zero-build admin surface for **one project**: edit the git-tracked
config, wire connector references, and see token/gate status — without any
secret touching git. Companion to the Citizen Portal (`server.py`): that one
*reads* the event stream, this one *manages configuration*.

See the design in [`../docs/ADMIN-PORTAL-DESIGN.md`](../docs/ADMIN-PORTAL-DESIGN.md).

## Run it

```powershell
$env:ASH_ADMIN_TOKEN = "<a strong admin credential>"
python portal/admin_server.py --repo C:/path/to/your/project --port 8790
```

Open **http://127.0.0.1:8790** and sign in with that credential. The server
binds to `127.0.0.1` only. With no `ASH_ADMIN_TOKEN` set it **fails closed**
(denies access) — that is intended.

## The two stores (why nothing secret reaches git)

| | Store A — config | Store B — secrets |
|---|---|---|
| What | `.ash/project.json`, `.ash/connectors.json` (connector *references*) | `ASH_GATE_KEY`, `.ash/approval/<TRACE>.json`, connector *credentials* |
| Where | git-tracked working tree | env vars + git-ignored `.ash.local/` |
| Portal | **edits** (validated) | **status only** — never the value |

## Tabs

- **Config** — edit the project/archetype fields. Save writes `.ash/project.json`
  in your working tree; **you** commit it through the normal gate. The portal
  never commits and never pushes.
- **Connectors** — edit the Jira site/project and GitHub owner/repo
  *references* (config). Each shows a credential **status** chip
  (`JIRA_API_TOKEN`, `GITHUB_PAT`): present (local) or missing. Set the actual
  credential in your env or `.ash.local/credentials.json` — never in config.
- **Tokens & gate** — read-only: is `ASH_GATE_KEY` present, and per trace is the
  approval token present / spec-approved / validly signed. Actions (key
  generation, PO approval) stay in the CLI and Jira.

## Guardrails

- A secret-shaped value typed into a config field is **rejected** on save.
- The config writer refuses any path outside the two Store-A files; writes are
  atomic (temp + rename) and append a `config_change` audit event
  (`.ash/events/_config.jsonl`, file names only).
- `.ash.local/` is git-ignored.

## Not in Phase 1

Multi-project / governance console, roles + SSO, key rotation and approval
issuance from the portal — see the design doc's Phase 2.
