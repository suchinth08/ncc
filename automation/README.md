# ASH automation — Trace mint (Jira → branch → signed approval)

This folder documents the **Trace automation** that turns a Jira item into a
governed ASH work-stream. The runnable copies ship **inside the archetype** so
they land in each project repo when you scaffold it:

- `archetypes/python-service/.github/workflows/trace-mint.yml` — the GitHub Action.
- `archetypes/python-service/automation/trace_mint.py` — the stdlib minting logic.

## What it does

| Jira signal | `repository_dispatch` type | Action | Result in the project repo |
|---|---|---|---|
| Story moved to **Ready** | `ash-ready` | `ready` | Creates branch `ash/<KEY>/<slug>`, seeds `.ash/ledger/<KEY>.json` with the ACs. |
| Spec **approved** by PO | `ash-spec-approved` | `approve` | Writes `.ash/approval/<KEY>.json`, an **HMAC-signed** spec-approval token. |

The commit gate (`ash-base` hook `gate_pretooluse.py`) refuses `git commit` /
`git push` / `gh pr create` unless a **valid signed, spec-approved token** for the
branch's trace is present. GitHub branch protection is the gate of record.

## Signing (pilot vs enterprise)

- **Pilot:** HMAC-SHA256 under a shared secret `ASH_GATE_KEY`. Symmetric; the same
  key signs (in the Action) and verifies (in the hook). Good enough to prove the
  control works end-to-end on synthetic data.
- **Enterprise:** upgrade to asymmetric signatures (Ed25519 / Sigstore) so the
  signer's private key never reaches a developer workstation. The token format and
  gate logic stay the same shape — only the crypto backend changes.

The canonical signing form in `trace_mint.py` matches
`plugins/ash-base/hooks/ash_core/signing.py` exactly (JSON, `sort_keys`,
`separators=(",",":")`), so tokens minted by the Action verify in the hook.

## Wiring Jira → GitHub

1. Store the signing secret in the project repo: `gh secret set ASH_GATE_KEY`
   (generate one with `scripts/gen-key.ps1` or `scripts/gen-key.sh`).
2. In Jira project automation, add two rules that POST a `repository_dispatch` to
   `https://api.github.com/repos/<owner>/<repo>/dispatches`:
   - On transition to **Ready** → `{ "event_type": "ash-ready", "client_payload": { "jira_key": "{{issue.key}}", "summary": "{{issue.summary}}", "acceptance": "<JSON list>" } }`
   - On **spec approved** → `{ "event_type": "ash-spec-approved", "client_payload": { "jira_key": "{{issue.key}}", "summary": "{{issue.summary}}", "acceptance": "<JSON list>", "action": "approve" } }`
   Authenticate with a fine-grained PAT (or GitHub App) that has `contents:write`.
3. Manual/testing: run **ash-trace-mint** from the repo's **Actions** tab with
   `jira_key`, `summary`, `acceptance`, and `action`.

> Pilot note: the Jira automation webhook is the only external wiring. No standing
> cloud service is required — GitHub Actions + Claude Code native cover the pilot.
