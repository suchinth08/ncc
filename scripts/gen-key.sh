#!/usr/bin/env bash
# Generate a random ASH_GATE_KEY (HMAC secret) for the ASH pilot.
# Pilot signing is symmetric (HMAC-SHA256): the SAME key signs tokens in the
# Trace Action and verifies them in the commit gate. Store it in BOTH places:
#   1. the project repo's Actions secret:  gh secret set ASH_GATE_KEY
#   2. each developer's session env:        export ASH_GATE_KEY="<key>"
# Enterprise replaces this with asymmetric keys (Ed25519 / Sigstore).
set -euo pipefail

key="$(openssl rand -base64 32)"

echo "ASH_GATE_KEY=${key}"
echo
echo "Store it as a GitHub Actions secret (run from the project repo):"
echo "  gh secret set ASH_GATE_KEY --body \"${key}\""
echo
echo "Set it for your local Claude Code session:"
echo "  export ASH_GATE_KEY=\"${key}\""
