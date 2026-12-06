#!/usr/bin/env bash
# Noise floor: the same suites several times, interleaved, in the focus box (2 cores / 4 threads, 4 GB).
# Usage: tools/noise.sh <tag>          e.g. tools/noise.sh nf   -> prof/suite/nf-ram-1, nf-linux-1, nf-pool-1, ...
# Run it detached (it takes about 6 hours):  setsid nohup tools/noise.sh nf > /dev/null 2>&1 &
# Progress and one line per finished suite go to prof/suite/<tag>-queue.txt. A suite that already has its
# "done" marker is skipped, so the same command carries on after an outage.
# Before each suite it waits until the SSD is at or below COOL (default 48 C) or has stopped cooling, at most 15 minutes: a hot SSD reads several times slower.
# Order: the first three are "all 10 prompts on three profiles"; the rest repeat them and add the lossy
# variant (cache-aware routing, margin 0.5) three times and a 3-thread run.
cd "$(dirname "$0")/.."
TAG=${1:?tag}; LOG=prof/suite/$TAG-queue.txt; mkdir -p prof/suite
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
DISK=$(lsblk -no PKNAME "$(df --output=source models | tail -1)")
ssdc() { echo $(( $(cat /sys/block/$DISK/device/hwmon*/temp1_input 2>/dev/null | head -1) / 1000 )); }
cool() {  # wait for the SSD to cool: until COOL (default 48 C), or until it has stopped falling for 2 minutes, at most 15 minutes
  local t=0 old; while [ "$(ssdc)" -gt "${COOL:-48}" ] && [ $t -lt 90 ]; do
    [ $((t % 12)) -eq 0 ] && { [ -n "$old" ] && [ "$(ssdc)" -ge "$old" ] && break; old=$(ssdc); }
    sleep 10; t=$((t+1)); done; }
temp() { for h in /sys/class/hwmon/hwmon*; do [ "$(cat $h/name)" = k10temp ] && echo $(( $(cat $h/temp1_input) / 1000 )); done; }
run() {  # run <name> <cap> [VAR=value ...]
  local name=$TAG-$1 cap=$2; shift 2
  if [ -e "prof/suite/$name/done" ]; then say "skip $name (done)"; return; fi
  local c0; c0=$(ssdc); cool
  say "start $name cap=$cap $* | cpu $(temp) C | ssd $(ssdc) C (was $c0 C before the cool-down)"
  env "$@" tools/suite.sh "$name" "$cap" > "prof/suite/$name.out" 2>&1
  local n; n=$(ls prof/suite/$name/p*/response-1.json 2>/dev/null | wc -l)
  [ "$n" -ge 10 ] && touch "prof/suite/$name/done"
  say "end   $name: $n responses | cpu $(temp) C | ssd $(ssdc) C | $(python3 tools/suitesum.py prof/suite/$name 2>&1 | tail -1)"
}
say "queue $TAG: power $(cat /sys/class/power_supply/AC/online 2>/dev/null) profile $(cat /sys/firmware/acpi/platform_profile 2>/dev/null) commit $(git rev-parse --short HEAD)"
run ram-1   12G
run linux-1 4G
run pool-1  4G POOL=2800
run m05-1   4G GGML_ROUTE_MARGIN=0.5
run ram-2   12G
run pool-2  4G POOL=2800
run m05-2   4G GGML_ROUTE_MARGIN=0.5
run linux-2 4G
run m05-3   4G GGML_ROUTE_MARGIN=0.5
run ram-t3  12G THREADS=3
run pool-t3 4G POOL=2800 THREADS=3
say "queue $TAG finished"
