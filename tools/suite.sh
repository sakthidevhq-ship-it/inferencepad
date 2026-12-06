#!/usr/bin/env bash
# Run a set of prompts through one server (source build with tracing), optionally under a RAM cap and a routing policy.
# Usage: tools/suite.sh <name> <cap e.g. 4G | none> [max_tokens=1000] [first N prompts=all]
# Env:   ONLY="3 5 7" (run only these prompt numbers)   PROMPTS=prompts/set2.txt   GGML_ROUTE_MARGIN=<m> (prefer experts already in RAM; changes output)   EXTRA="<server flags>"
#        POOL=<MB> (expert pool: the server keeps experts in its own slots and loads/drops them itself, see patches/apply_pool.py)
#        CPUS=0-3 THREADS=4 (default: the benchmark device, 2 cores / 4 threads; the server is pinned to these logical CPUs with taskset.
#          CPUS=all THREADS=6 gives the old setup with no pinning). The logging helpers are kept on CPUs 6-11, away from the server.
#        TEMPLATE=prompts/template-20b-2026-11-26.jinja (the model's own prompt template with "Current date" fixed to 2026-11-26, so runs
#          on different days give the same text. TEMPLATE=model uses the template inside the model file, which puts in today's date)
# The server runs with --cache-ram 0: by default it keeps a copy of every finished prompt in its own memory (16-26 MB each here),
# which under a 4 GB cap pushes model weights out of RAM as a suite goes on (LOG.md, 2026-12-06). EXTRA="--cache-ram 8192" brings that back.
#        EXACT=1 (also check what is in RAM inside the server before/after every step: exact, but slows the run)
# Logging is kept out of the measurement: the trace goes through a pipe to a writer outside the RAM cap, and what is in RAM
# CPU time and stall time come from tools/cgwatch.py (-> cg.tsv, needs a cap), and what is in RAM
# SSD and CPU temperature and CPU frequency are sampled by tools/tempwatch.py (-> temp.tsv); the SSD temperature at the start and end of
# each prompt is also printed and written to meta.txt (ssd_c=start-end). A hot SSD reads several times slower.
# is sampled by tools/ramwatch.py, a separate process outside the cap (-> ram.bin, and a small shared file the routing policy reads).
# Writes prof/suite/<name>/trace.tsv and prof/suite/<name>/pNN/{meta.txt,response-1.json,experts.txt} (tools/experts.py is run on each pNN at the end).
cd "$(dirname "$0")/.."
NAME=$1; CAP=$2; N=${3:-1000}; FIRST=${4:-999}
PROMPTS=${PROMPTS:-prompts/set2.txt}; EXE=./build/bin/llama-server
TEMPLATE=${TEMPLATE:-prompts/template-20b-2026-11-26.jinja}; TPL=(); [ "$TEMPLATE" != model ] && TPL=(--chat-template-file "$TEMPLATE")
M=models/gpt-oss-20b-Q4_K_M.gguf; IP=$(tailscale ip -4); OUT=prof/suite/$NAME
DISK=$(lsblk -no PKNAME "$(df --output=source "$M" | tail -1)")
rd() { echo $(( $(awk '{print $3}' /sys/block/$DISK/stat) / 2048 )); }
ssdc() { echo $(( $(cat /sys/block/$DISK/device/hwmon*/temp1_input 2>/dev/null | head -1) / 1000 )); }   # SSD temperature, C
./stop.sh >/dev/null 2>&1; sleep 2
python3 -c 'import os,sys; fd=os.open(sys.argv[1],os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)' "$M"
rm -rf "$OUT"; mkdir -p "$OUT"
CPUS=${CPUS:-0-3}; THREADS=${THREADS:-4}; PIN=(); HELP=()
if [ "$CPUS" != all ]; then PIN=(taskset -c "$CPUS"); HELP=(taskset -c 6-11); fi
FIFO=/tmp/suite-trace.$$; rm -f "$FIFO"; mkfifo "$FIFO"; "${HELP[@]}" cat "$FIFO" > "$OUT/trace.tsv" & CATPID=$!
export GGML_NODE_TRACE="$FIFO"; [ -n "$EXACT" ] && export GGML_TRACE_RES=1
RAMF=/dev/shm/expert-ram; rm -f "$RAMF"
"${HELP[@]}" python3 tools/ramwatch.py "$M" --shm "$RAMF" --log "$OUT/ram.bin" --interval 0.05 2> "$OUT/ramwatch.log" & WATCH=$!
until [ -s "$RAMF" ]; do sleep 0.1; kill -0 $WATCH 2>/dev/null || { echo "ramwatch died"; cat "$OUT/ramwatch.log"; exit 1; }; done
"${HELP[@]}" python3 tools/tempwatch.py "$DISK" "$OUT/temp.tsv" & TEMPW=$!   # SSD and CPU temperature, CPU frequency
export GGML_ROUTE_RAMFILE="$RAMF"
[ -n "$POOL" ] && export GGML_EXPERT_POOL_MB="$POOL"
WRAP=(); [ "$CAP" != none ] && WRAP=(systemd-run --user --scope --quiet --unit="suite-$$" -p MemoryMax="$CAP" -p MemorySwapMax=0)
T0=$(date +%s.%N)
"${WRAP[@]}" "${PIN[@]}" "$EXE" -m "$M" --alias gpt-oss-20b --host "$IP" --port 8080 -t "$THREADS" -c 4096 --jinja "${TPL[@]}" --no-repack --cache-ram 0 $EXTRA > server.log 2>&1 &
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.3; pgrep -f "[l]lama-server.*--alias gpt-oss-20b" >/dev/null || { echo "server died"; tail -5 server.log; exit 1; }; done
LOAD=$(echo "$(date +%s.%N) - $T0" | bc)
CGW=; SPID=$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b" | head -1)
if [ "$CAP" != none ]; then "${HELP[@]}" python3 tools/cgwatch.py "/sys/fs/cgroup$(cut -d: -f3 /proc/$SPID/cgroup)" "$OUT/cg.tsv" & CGW=$!; fi   # CPU time and stall counters of the capped group
echo "== $NAME | cap $CAP | cpus $CPUS, $THREADS threads | margin ${GGML_ROUTE_MARGIN:-0} | pool ${POOL:-0} | template $TEMPLATE | load ${LOAD}s"
i=0
while IFS= read -r PROMPT && [ $i -lt "$FIRST" ]; do
  [ -z "$PROMPT" ] && continue
  i=$((i+1)); [ -n "$ONLY" ] && ! echo " $ONLY " | grep -q " $i " && continue
  D=$OUT/p$(printf %02d $i); mkdir -p "$D"
  BODY=$(python3 -c 'import json,sys; print(json.dumps({"model":"gpt-oss-20b","messages":[{"role":"user","content":sys.argv[1]}],"max_tokens":int(sys.argv[2]),"temperature":0,"seed":1,"cache_prompt":False}))' "$PROMPT" "$N")
  R1=$(rd); C0=$(ssdc); M0=$(python3 -c "import time; print(time.monotonic_ns())")
  curl -s -m 3000 "http://$IP:8080/v1/chat/completions" -H "Content-Type: application/json" -d "$BODY" > "$D/response-1.json"
  M1=$(python3 -c "import time; print(time.monotonic_ns())"); MBR=$(( $(rd) - R1 ))
  echo "cap=$CAP cpus=$CPUS threads=$THREADS exe=$EXE load_s=$LOAD max_tokens=$N req_start_ns=$M0 req_end_ns=$M1 ssd_mb=$MBR ssd_c=$C0-$(ssdc) margin=${GGML_ROUTE_MARGIN:-0} pool=${POOL:-0} logging=$([ -n "$EXACT" ] && echo exact || echo light) template=$TEMPLATE prompts=$PROMPTS prompt=$PROMPT" > "$D/meta.txt"
  python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); t=r["timings"]; print("   p%s: prompt %d tok %.1fs | gen %d tok %.1fs %.2f tok/s | finish=%s | SSD %s MB, %s C" % (sys.argv[2], t["prompt_n"], t["prompt_ms"]/1000, t["predicted_n"], t["predicted_ms"]/1000, t["predicted_per_second"], r["choices"][0]["finish_reason"], sys.argv[3], sys.argv[4]))' "$D/response-1.json" "$i" "$MBR" "$C0-$(ssdc)"
done < "$PROMPTS"
./stop.sh >/dev/null
kill $WATCH $CGW $TEMPW 2>/dev/null; wait $CATPID 2>/dev/null; rm -f "$FIFO"
for D in "$OUT"/p*; do python3 tools/experts.py "$D" > "$D/experts.txt" 2>&1 || echo "experts.py failed for $D"; done
