#!/usr/bin/env bash
# Capture the skepparklar.se header logo as a transparent PNG at device scale 16.
# Needs Node 22 (built-in WebSocket) and the Playwright headless Chromium already
# on this machine. Output is committed so builds need no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
bin="${CHROME_BIN:-$HOME/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell}"
profile="$(mktemp -d "${TMPDIR:-/tmp}/skepparklar-logo.XXXXXX")"
trap 'rm -rf "$profile"' EXIT
node "$here/capture-skepparklar-logo.mjs" "$bin" "$profile" \
  "$root/blender/skipper/refs/skepparklar-logo.png"
