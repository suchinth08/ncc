# ASH managed settings — governed plugin enablement

`managed-settings.json` force-enables the ASH marketplace (`ncc`) and its three
plugins for a developer's Claude Code, and pins the signing key reference. In the
**pilot** this is optional — a developer can enable the plugins per-project (see
below). In the **enterprise** profile this file is pushed by MDM so enablement is
not a developer choice.

## What it declares

- `extraKnownMarketplaces.ncc` → the `suchinth08/ncc` GitHub marketplace.
- `enabledPlugins` → `ash-base`, `ash-subagents`, `ash-sop-nongxp` all on.
- `env.ASH_GATE_KEY` → **placeholder only.** Inject the real value from your OS
  secret store / Key Vault; never commit a real key.

> The exact managed-settings schema can drift between Claude Code versions —
> validate on your target version before an MDM rollout. The per-project path
> below always works for the pilot.

## Pilot enablement (per-project, no MDM)

From a project repo scaffolded off the archetype:

```powershell
claude plugin marketplace add suchinth08/ncc
claude plugin install ash-base@ncc --scope project
claude plugin install ash-subagents@ncc --scope project
claude plugin install ash-sop-nongxp@ncc --scope project
```

The archetype's `.claude/settings.json` already lists these under `enabledPlugins`,
so once the marketplace is added they load for everyone who clones the project.

Set the signing key for the session:

```powershell
$env:ASH_GATE_KEY = "<value from scripts\gen-key.ps1>"
```

## Enterprise deployment (MDM)

Place `managed-settings.json` at Claude Code's managed-settings location for your
OS and push it with your MDM (Intune / Jamf). Managed settings override user and
project settings, so plugin enablement, the marketplace source, and the key
reference are enforced, not chosen. Pair with `allowManagedHooksOnly` and an MCP
allowlist for a locked-down fleet.
