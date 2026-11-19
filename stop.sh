#!/usr/bin/env bash
pkill -f "[l]lama-server.*--alias gpt-oss-20b" && echo stopped || echo "not running"
