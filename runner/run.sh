#!/usr/bin/env bash
# Overnight fleet: needs OPENROUTER_API_KEY, HELIX_EDITOR_SEED, HELIX_READER_SEED, and push access to origin.
set -euo pipefail
cd "$(dirname "$0")/.."
source "$HOME/.nvm/nvm.sh" >/dev/null 2>&1 || true
exec python3 -u runner/fleet.py "$@"
