#!/usr/bin/env bash
# Overnight fleet: needs OPENROUTER_API_KEY, HELIX_EDITOR_SEED, HELIX_READER_SEED, and push
# access to origin (GITHUB_TOKEN if the ambient git credentials cannot push).
set -euo pipefail
cd "$(dirname "$0")/.."
source "$HOME/.nvm/nvm.sh" >/dev/null 2>&1 || true
if [ -n "${GITHUB_TOKEN:-}" ]; then
  export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraheader
  GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 -w0)"
  export GIT_CONFIG_VALUE_0
  git remote set-url origin https://github.com/wetwareorg/helix-1.git
fi
exec python3 -u runner/fleet.py "$@"
