#!/usr/bin/env bash
# Usage: scripts/skipper-bench.sh <off|force> <tier> <WxH>
# Drives full Chromium (GPU on) against `vite preview` for one 60 s ?perf=1 window
# and prints the [skipper-perf] JSON, the phase log and the GPU renderer string.
# Needs a prior `npm run build`. Kills only the processes it started.
set -u
MODE=${1:?mode: off|force}
TIER=${2:?tier}
SIZE=${3:?WxH}
CHROME=${CHROME:-$HOME/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/skipper-bench.XXXXXX")
PIDS=()
cleanup() {
  for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done
  rm -rf "$WORK"
}
trap cleanup EXIT

PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
(cd "$ROOT" && exec npx vite preview --port "$PORT" --strictPort --host 127.0.0.1 >"$WORK/preview.log" 2>&1) &
PIDS+=($!)
for _ in $(seq 1 50); do curl -sf "http://127.0.0.1:$PORT/" >/dev/null && break; sleep 0.2; done

URL="http://127.0.0.1:$PORT/?skipper=$MODE&perf=1&quality=$TIER&cond=fair-breeze"
for ANGLE in vulkan gl; do
  LOG="$WORK/chrome-$ANGLE.log"
  "$CHROME" --headless=new --no-sandbox --user-data-dir="$WORK/profile-$ANGLE" \
    --window-size="${SIZE/x/,}" --use-angle="$ANGLE" --enable-features=Vulkan \
    --ignore-gpu-blocklist --enable-gpu-rasterization --disable-background-timer-throttling \
    --disable-renderer-backgrounding --enable-logging=stderr --v=0 "$URL" >"$LOG" 2>&1 &
  CP=$!
  PIDS+=("$CP")
  # Wait for the result line, a dead browser, or the 150 s ceiling.
  for _ in $(seq 1 150); do
    grep -q '\[skipper-perf\]' "$LOG" && break
    kill -0 "$CP" 2>/dev/null || break
    sleep 1
  done
  kill "$CP" 2>/dev/null; wait "$CP" 2>/dev/null
  if grep -q '\[skipper-perf\]' "$LOG"; then break; fi
  echo "angle=$ANGLE produced no result; trying next" >&2
done

echo "angle: $ANGLE"
grep -o '\[skipper-renderer\].*' "$LOG" | head -1 | sed 's/", source.*//'
grep -o '\[skipper-phase\] [a-z]* [0-9.]*' "$LOG"
grep -o '\[skipper-perf\] {.*}' "$LOG" | sed 's/", source.*//' | head -1 || true
