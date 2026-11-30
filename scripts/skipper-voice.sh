#!/usr/bin/env bash
# Turns the owner's raw takes in files/skipper-voice/<line-id>.* into the clips the
# skipper plays: trimmed of silence, levelled to -16 LUFS, mono AAC at 64 kbps, in
# src/skipper/voice/<line-id>.m4a. Line ids are read from src/skipper/config.ts, so
# a misnamed take fails here instead of silently never playing.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
raw_dir="$root/files/skipper-voice"
out_dir="$root/src/skipper/voice"
config="$root/src/skipper/config.ts"
max_kb=60

command -v ffmpeg >/dev/null || { echo "ffmpeg is not installed" >&2; exit 1; }

# Every `id: '...'` in the config is a line id.
mapfile -t ids < <(grep -oE "id: '[a-z0-9-]+'" "$config" | sed -E "s/id: '(.*)'/\1/")
[ "${#ids[@]}" -gt 0 ] || { echo "no line ids found in $config" >&2; exit 1; }

shopt -s nullglob nocaseglob
raws=("$raw_dir"/*.{wav,m4a,mp3,ogg,flac,aac,webm,opus})
shopt -u nocaseglob

if [ "${#raws[@]}" -eq 0 ]; then
  echo "No raw takes in files/skipper-voice/ (expected <line-id>.wav, .m4a, .mp3, ...). Nothing to do."
  echo "Line ids: ${ids[*]}"
  # Clips already in the output directory are still worth listing below.
  compgen -G "$out_dir/*.m4a" >/dev/null || exit 0
fi

mkdir -p "$out_dir"
failed=0
declare -A seen=()

for raw in "${raws[@]}"; do
  file="$(basename "$raw")"
  id="${file%.*}"
  if [[ ! " ${ids[*]} " == *" $id "* ]]; then
    echo "ERROR: $file is not a line id (known: ${ids[*]})" >&2
    failed=1
    continue
  fi
  if [ -n "${seen[$id]:-}" ]; then
    echo "ERROR: two raw takes for '$id': ${seen[$id]} and $file" >&2
    failed=1
    continue
  fi
  seen[$id]="$file"

  # Silence is cut from the front, then from the back by reversing the stream.
  trim="silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05"
  ffmpeg -nostdin -loglevel error -y -i "$raw" \
    -af "$trim,areverse,$trim,areverse,loudnorm=I=-16:TP=-1.5:LRA=11" \
    -ac 1 -c:a aac -b:a 64k -movflags +faststart "$out_dir/$id.m4a" \
    || { echo "ERROR: ffmpeg failed on $file" >&2; failed=1; }
done

# The table covers everything in the output directory, not just this run, so a
# processed clip whose raw take is gone (or the reverse) is visible rather than silent.
printf '\n%-12s %8s %6s  %s\n' id seconds KB note
for id in "${ids[@]}"; do
  clip="$out_dir/$id.m4a"
  if [ -f "$clip" ]; then
    secs="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$clip" | awk '{printf "%.1f", $1}')"
    kb=$(( ($(stat -c %s "$clip") + 1023) / 1024 ))
    note=""
    [ -n "${seen[$id]:-}" ] || note="no raw take: left over from an earlier run"
    [ "$kb" -le "$max_kb" ] || note="WARNING: over ${max_kb} KB"
    printf '%-12s %8s %6s  %s\n' "$id" "$secs" "$kb" "$note"
  else
    printf '%-12s %8s %6s  %s\n' "$id" - - "no clip (bubble only)"
  fi
done

exit "$failed"
