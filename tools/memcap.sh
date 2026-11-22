#!/usr/bin/env bash
# Run the server with a hard RAM cap (file cache included) to imitate a model that does not fit in RAM.
# Usage: tools/memcap.sh <cap e.g. 6G> [max_tokens]     No sudo needed. Always uses --no-repack.
cd "$(dirname "$0")/.."
CAP=$1; N=${2:-48}
M=models/gpt-oss-20b-Q4_K_M.gguf
IP=$(tailscale ip -4)
DISK=$(lsblk -no PKNAME "$(df --output=source "$M" | tail -1)")
./stop.sh >/dev/null 2>&1; sleep 2
python3 -c 'import os,sys; fd=os.open(sys.argv[1],os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)' "$M"
rd() { echo $(( $(awk '{print $3}' /sys/block/$DISK/stat) / 2048 )); }
T0=$(date +%s.%N); R0=$(rd)
systemd-run --user --scope --quiet --unit="memcap-$$" -p MemoryMax="$CAP" -p MemorySwapMax=0 \
  ./llama-b12554/llama-server -m "$M" --alias gpt-oss-20b --host "$IP" --port 8080 -t 6 -c 4096 --jinja --no-repack \
  > server.log 2>&1 < /dev/null &
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.3; pgrep -f "[l]lama-server.*--alias gpt-oss-20b" >/dev/null || { echo "server died"; tail -3 server.log; exit 1; }; done
CG=/sys/fs/cgroup$(grep -o '/user.slice.*' /proc/$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b")/cgroup)
printf "== cap %s | load %.1fs, SSD read %d MB | in cap now: %d MB, model file in RAM: %d MB\n" "$CAP" "$(echo "$(date +%s.%N) - $T0" | bc)" \
  "$(( $(rd) - R0 ))" "$(( $(cat $CG/memory.current) / 1048576 ))" "$(( $(fincore -b -n -o RES "$M") / 1048576 ))"
for i in 1 2; do
  R1=$(rd)
  curl -s -m 900 "http://$IP:8080/v1/chat/completions" -H "Content-Type: application/json" \
    -d "{\"model\":\"gpt-oss-20b\",\"messages\":[{\"role\":\"user\",\"content\":\"What is your name\"}],\"max_tokens\":$N,\"temperature\":0,\"seed\":1,\"cache_prompt\":false}" \
    | python3 -c 'import json,sys; t=json.load(sys.stdin)["timings"]; print("   prompt %d tok at %.1f tok/s | generated %d tok at %.2f tok/s (%.0f ms each)" % (t["prompt_n"],t["prompt_per_second"],t["predicted_n"],t["predicted_per_second"],t["predicted_per_token_ms"]), end="")'
  echo " | SSD read $(( $(rd) - R1 )) MB"
done
./stop.sh >/dev/null
