#!/usr/bin/env bash
# Start gpt-oss-20b on CPU with llama.cpp. OpenAI-compatible API on the Tailscale address, port 8080.
# Knobs (env vars): BIN=prebuilt|source  THREADS=6  CTX=4096  MODEL=<gguf>  EXTRA="<more llama-server flags>"
cd "$(dirname "$0")"
BIN=${BIN:-prebuilt}; THREADS=${THREADS:-6}; CTX=${CTX:-4096}; MODEL=${MODEL:-models/gpt-oss-20b-Q4_K_M.gguf}
case $BIN in prebuilt) EXE=./llama-b12554/llama-server ;; source) EXE=./build/bin/llama-server ;; *) EXE=$BIN ;; esac
pgrep -f "[l]lama-server.*--alias gpt-oss-20b" >/dev/null && { echo "already running (./stop.sh first)"; exit 1; }
nohup "$EXE" -m "$MODEL" --alias gpt-oss-20b --host "$(tailscale ip -4)" --port 8080 -t "$THREADS" -c "$CTX" --jinja ${EXTRA:-} > server.log 2>&1 < /dev/null &
echo "BIN=$BIN THREADS=$THREADS CTX=$CTX MODEL=$MODEL EXTRA=${EXTRA:-}" > server.conf
echo "started pid $! ($(cat server.conf)); log: ~/gpt-oss/server.log"
