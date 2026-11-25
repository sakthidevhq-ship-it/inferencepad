#!/usr/bin/env bash
# Routing-margin sweep under a RAM cap, on the prompts that finish within the token limit.
# Usage: tools/sweep.sh <cap> "<margins>"   e.g. tools/sweep.sh 4G "0 0.1 0.25 0.5 1"
cd "$(dirname "$0")/.."
CAP=$1; export ONLY=${ONLY:-"3 5 6 7 8 10"}
for m in $2; do
  if [ "$m" = 0 ]; then unset GGML_ROUTE_MARGIN; else export GGML_ROUTE_MARGIN=$m; fi
  tools/suite.sh "cap$CAP-m$m" "$CAP" 400
  sync
done
echo SWEEP-DONE
