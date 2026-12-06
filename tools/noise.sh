#!/usr/bin/env bash
# Noise floor: the same suites several times, interleaved, in the focus box (2 cores / 4 threads, 4 GB).
# Usage: tools/noise.sh <tag>          e.g. tools/noise.sh nf   -> prof/suite/nf-ram-1, nf-linux-1, nf-pool-1, ...
# Run it detached (it takes about 6 hours):  setsid nohup tools/noise.sh nf > /dev/null 2>&1 &
# Progress and one line per finished suite go to prof/suite/<tag>-queue.log. A suite that already has its
# "done" marker is skipped, so the same command carries on after an outage.
# Order: the first three are "all 10 prompts on three profiles"; the rest repeat them and add the lossy
# variant (cache-aware routing, margin 0.5) three times and a 3-thread run.
cd "$(dirname "$0")/.."
TAG=${1:?tag}; LOG=prof/suite/$TAG-queue.log; mkdir -p prof/suite
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
temp() { for h in /sys/class/hwmon/hwmon*; do [ "$(cat $h/name)" = k10temp ] && echo $(( $(cat $h/temp1_input) / 1000 )); done; }
run() {  # run <name> <cap> [VAR=value ...]
  local name=$TAG-$1 cap=$2; shift 2
  if [ -e "prof/suite/$name/done" ]; then say "skip $name (done)"; return; fi
  say "start $name cap=$cap $* | cpu $(temp) C"
  env "$@" tools/suite.sh "$name" "$cap" > "prof/suite/$name.out" 2>&1
  local n; n=$(ls prof/suite/$name/p*/response-1.json 2>/dev/null | wc -l)
  [ "$n" -ge 10 ] && touch "prof/suite/$name/done"
  say "end   $name: $n responses | cpu $(temp) C | $(python3 tools/suitesum.py prof/suite/$name 2>&1 | tail -1)"
}
say "queue $TAG: power $(cat /sys/class/power_supply/AC/online 2>/dev/null) profile $(cat /sys/firmware/acpi/platform_profile 2>/dev/null) commit $(git rev-parse --short HEAD)"
run ram-1   12G
run linux-1 4G
run pool-1  4G POOL=2800
run m05-1   4G GGML_ROUTE_MARGIN=0.5
run ram-2   12G
run pool-2  4G POOL=2800
run m05-2   4G GGML_ROUTE_MARGIN=0.5
run ram-t3  12G THREADS=3
run linux-2 4G
run m05-3   4G GGML_ROUTE_MARGIN=0.5
run pool-t3 4G POOL=2800 THREADS=3
run ram-3   12G
say "queue $TAG finished"
