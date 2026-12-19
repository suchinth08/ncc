# Generate a random ASH_GATE_KEY (HMAC secret) for the ASH pilot.
# Pilot signing is symmetric (HMAC-SHA256): the SAME key signs tokens in the
# Trace Action and verifies them in the commit gate. Store it in BOTH places:
#   1. the project repo's Actions secret:  gh secret set ASH_GATE_KEY
#   2. each developer's session env:        $env:ASH_GATE_KEY = "<key>"
# Enterprise replaces this with asymmetric keys (Ed25519 / Sigstore).

$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$key = [Convert]::ToBase64String($bytes)

Write-Host "ASH_GATE_KEY=$key"
Write-Host ""
Write-Host "Store it as a GitHub Actions secret (run from the project repo):"
Write-Host "  gh secret set ASH_GATE_KEY --body `"$key`""
Write-Host ""
Write-Host "Set it for your local Claude Code session:"
Write-Host "  `$env:ASH_GATE_KEY = `"$key`""
