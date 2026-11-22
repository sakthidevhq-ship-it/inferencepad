#!/usr/bin/env bash
# Run the server with a hard RAM cap (file cache included) to imitate a model that does not fit in RAM.
# Usage: tools/memcap.sh <cap e.g. 6G | none> [max_tokens]      No sudo needed. Always uses --no-repack.
# Env:   EXE=<llama-server binary>  PROMPT="..."  REQS=<how many times to ask, default 2>
#        OUT=<dir: save response JSON, and a per-step trace if EXE is the source build>
cd "$(dirname "$0")/.."
CAP=$1; N=${2:-48}
EXE=${EXE:-./llama-b12554/llama-server}; PROMPT=${PROMPT:-What is your name}; REQS=${REQS:-2}
M=models/gpt-oss-20b-Q4_K_M.gguf
IP=$(tailscale ip -4)
DISK=$(lsblk -no PKNAME "$(df --output=source "$M" | tail -1)")
./stop.sh >/dev/null 2>&1; sleep 2
python3 -c 'import os,sys; fd=os.open(sys.argv[1],os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)' "$M"
rd() { echo $(( $(awk '{print $3}' /sys/block/$DISK/stat) / 2048 )); }
if [ -n "$OUT" ]; then mkdir -p "$OUT"; export GGML_NODE_TRACE="$PWD/$OUT/trace.tsv"; rm -f "$GGML_NODE_TRACE"; fi
WRAP=(); [ "$CAP" != none ] && WRAP=(systemd-run --user --scope --quiet --unit="memcap-$$" -p MemoryMax="$CAP" -p MemorySwapMax=0)
T0=$(date +%s.%N); R0=$(rd)
"${WRAP[@]}" "$EXE" -m "$M" --alias gpt-oss-20b --host "$IP" --port 8080 -t 6 -c 4096 --jinja --no-repack > server.log 2>&1 < /dev/null &
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.3; pgrep -f "[l]lama-server.*--alias gpt-oss-20b" >/dev/null || { echo "server died"; tail -3 server.log; exit 1; }; done
PID=$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b")
LOAD=$(echo "$(date +%s.%N) - $T0" | bc)
printf "== cap %s | %s | load %.1fs, SSD read %d MB | model file in RAM: %d MB\n" "$CAP" "$EXE" "$LOAD" "$(( $(rd) - R0 ))" "$(( $(fincore -b -n -o RES "$M") / 1048576 ))"
BODY=$(python3 -c 'import json,sys; print(json.dumps({"model":"gpt-oss-20b","messages":[{"role":"user","content":sys.argv[1]}],"max_tokens":int(sys.argv[2]),"temperature":0,"seed":1,"cache_prompt":False}))' "$PROMPT" "$N")
for i in $(seq 1 "$REQS"); do
  R1=$(rd); RESP=$(mktemp); M0=$(python3 -c "import time; print(time.monotonic_ns())")
  curl -s -m 3000 "http://$IP:8080/v1/chat/completions" -H "Content-Type: application/json" -d "$BODY" > "$RESP"
  python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["timings"]; print("   prompt %d tok in %.2fs (%.1f tok/s) | generated %d tok in %.1fs, %.2f tok/s (%.0f ms each)" % (t["prompt_n"],t["prompt_ms"]/1000,t["prompt_per_second"],t["predicted_n"],t["predicted_ms"]/1000,t["predicted_per_second"],t["predicted_per_token_ms"]), end="")' "$RESP"
  echo " | SSD read $(( $(rd) - R1 )) MB"
  if [ -n "$OUT" ]; then cp "$RESP" "$OUT/response-$i.json"; echo "cap=$CAP exe=$EXE load_s=$LOAD max_tokens=$N req_start_ns=$M0 req_end_ns=$(python3 -c "import time; print(time.monotonic_ns())") ssd_mb=$(( $(rd) - R1 )) prompt=$PROMPT" > "$OUT/meta.txt"; fi
  rm -f "$RESP"
done
./stop.sh >/dev/null
