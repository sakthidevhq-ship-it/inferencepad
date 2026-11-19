#!/usr/bin/env bash
# Build llama.cpp from source, tuned for this CPU (Zen 2). Edit the cmake flags here to try build-level optimisations.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
cd "$(dirname "$0")"
TAG=${TAG:-b12554}
if [[ ! -f src/CMakeLists.txt ]]; then
  curl -sL --retry 5 "https://github.com/ggml-org/llama.cpp/archive/refs/tags/$TAG.tar.gz" | tar xz --strip-components=1 -C src
fi
uvx cmake -S src -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_SERVER=ON
uvx cmake --build build -j 6 --target llama-server llama-bench llama-cli
ls -la build/bin | head -20
echo BUILD_OK
