#!/usr/bin/env bash
# Start the server with the given extra flags, show where its memory is, run the same request twice, show again.
# Usage: tools/memrun.sh "<extra llama-server flags>"
cd "$(dirname "$0")/.."
IP=$(tailscale ip -4)
./stop.sh >/dev/null 2>&1; sleep 2
EXTRA="$1" ./start.sh >/dev/null
until curl -sf "http://$IP:8080/health" >/dev/null 2>&1; do sleep 0.5; done
PID=$(pgrep -f "[l]lama-server.*--alias gpt-oss-20b")
echo "== [$1] after load"; tools/smaps.py "$PID" 3
for i in 1 2; do
  curl -s "http://$IP:8080/v1/chat/completions" -H "Content-Type: application/json" \
    -d '{"model":"gpt-oss-20b","messages":[{"role":"user","content":"What is your name?"}],"max_tokens":120,"temperature":0,"seed":1,"cache_prompt":false}' \
    | python3 -c 'import json,sys; t=json.load(sys.stdin)["timings"]; print("request: prompt",round(t["prompt_per_second"],1),"tok/s, gen",round(t["predicted_per_second"],1),"tok/s")'
done
echo "== [$1] after 2 requests"; tools/smaps.py "$PID" 3
free -m | sed -n 2,3p
