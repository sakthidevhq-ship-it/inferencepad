#!/usr/bin/env bash
# Cold-start timeline for one question: time, SSD reads, swap, and where the model sits, at each stage.
# Usage: tools/timeline.sh "<extra llama-server flags>"
cd "$(dirname "$0")/.."
M=models/gpt-oss-20b-Q4_K_M.gguf
IP=$(tailscale ip -4)
DISK=$(lsblk -no PKNAME "$(df --output=source "$M" | tail -1)")
./stop.sh >/dev/null 2>&1; sleep 2
python3 -c 'import os,sys; fd=os.open(sys.argv[1],os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)' "$M"
T0=$(date +%s.%N); R0=$(awk '{print $3}' /sys/block/$DISK/stat); W0=$(awk '{print $7}' /sys/block/$DISK/stat)
SI0=$(awk '/^pswpin/{print $2}' /proc/vmstat); SO0=$(awk '/^pswpout/{print $2}' /proc/vmstat)
snap() {
  local t r w si so res anon
  t=$(echo "$(date +%s.%N) - $T0" | bc)
  r=$(( ($(awk '{print $3}' /sys/block/$DISK/stat) - R0) / 2048 )); w=$(( ($(awk '{print $7}' /sys/block/$DISK/stat) - W0) / 2048 ))
  si=$(( ($(awk '/^pswpin/{print $2}' /proc/vmstat) - SI0) / 256 )); so=$(( ($(awk '/^pswpout/{print $2}' /proc/vmstat) - SO0) / 256 ))
  res=$(( $(fincore -b -n -o RES "$M") / 1048576 ))
  anon=0; [ -n "$PID" ] && anon=$(( $(awk '/RssAnon/{print $2}' /proc/$PID/status) / 1024 ))
  printf "%-22s t=%6.1fs | SSD read %6d MB, written %5d MB | swap in %5d MB, out %5d MB | file in RAM %5d MB | private %5d MB | free %5d MB\n" \
    "$1" "$t" "$r" "$w" "$si" "$so" "$res" "$anon" "$(free -m | awk 'NR==2{print $4}')"
}
PID=""; echo "== flags: [$1]  disk: $DISK"; snap "cold, before start"
EXTRA="$1" ./start.sh >/dev/null
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.2; done
PID=$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b"); snap "loaded, ready"
for i in 1 2; do
  curl -s "http://$IP:8080/v1/chat/completions" -H "Content-Type: application/json" \
    -d '{"model":"gpt-oss-20b","messages":[{"role":"user","content":"What is your name"}],"max_tokens":300,"temperature":0,"seed":1,"cache_prompt":false}' \
    | python3 -c 'import json,sys; r=json.load(sys.stdin); t=r["timings"]; print("   request: prompt %d tokens in %.2fs (%.1f tok/s) | generated %d tokens in %.2fs (%.1f tok/s, %.0f ms each) | answer: %s" % (t["prompt_n"],t["prompt_ms"]/1000,t["prompt_per_second"],t["predicted_n"],t["predicted_ms"]/1000,t["predicted_per_second"],t["predicted_per_token_ms"],r["choices"][0]["message"]["content"]))'
  snap "after request $i"
done
./stop.sh >/dev/null
