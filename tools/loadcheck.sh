#!/usr/bin/env bash
# How much of the model file is in RAM (page cache) before load, after load, after one request.
cd "$(dirname "$0")/.."
M=models/gpt-oss-20b-Q4_K_M.gguf
IP=$(tailscale ip -4)
res() { echo "$1: $(fincore -b -n -o RES,PAGES,SIZE $M)  | $(free -m | awk 'NR==2{print "buff/cache MB " $6 ", free MB " $4}')"; }
./stop.sh 2>/dev/null; sleep 1
res "before start      "
T0=$(date +%s.%N)
./start.sh >/dev/null
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.5; done
T1=$(date +%s.%N)
echo "ready after $(echo "$T1 - $T0" | bc) s"
res "after load (ready)"
PID=$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b")
grep -E "VmRSS|RssAnon|RssFile" /proc/$PID/status | tr '\n' ' '; echo
curl -s "http://$IP:8080/v1/chat/completions" -H 'Content-Type: application/json' \
  -d '{"model":"gpt-oss-20b","messages":[{"role":"user","content":"What is your name?"}],"max_tokens":120,"temperature":0,"seed":1}' \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); t=r["timings"]; m=r["choices"][0]["message"]; print("prompt tokens",t["prompt_n"],"at",round(t["prompt_per_second"],1),"tok/s; generated",t["predicted_n"],"at",round(t["predicted_per_second"],1),"tok/s"); print("reasoning:",(m.get("reasoning_content") or "")[:300]); print("answer:",m.get("content"))'
res "after 1 request   "
grep -E "VmRSS|RssAnon|RssFile" /proc/$PID/status | tr '\n' ' '; echo
./stop.sh; sleep 1
res "after stop        "
