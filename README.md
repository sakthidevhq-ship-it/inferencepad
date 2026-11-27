# thinkpad-inference

Running large open-weight LLMs on a ThinkPad (CPU only), measuring it, and making it faster one change at a time.

- Where things stand and what is next (read this first): [STATUS.md](STATUS.md)
- Why and where this is going: [PLAN.md](PLAN.md)
- What has been done and found so far, dated entries: [LOG.md](LOG.md)
- Independent review and feasibility maths (26 Nov 2026): [docs/review-2026-11-26.md](docs/review-2026-11-26.md)

## Machine

| | |
|---|---|
| Host | `<thinkpad-host>` (Tailscale `<thinkpad-ip>`), Ubuntu 26.04 |
| CPU | Ryzen 5 4600U, 6 cores / 12 threads, AVX2 |
| RAM | 2 x 8 GB DDR4 at 2400 MT/s, 13.7 GB usable, 4 GB swap. 640 MB at `0x3d0000000` is excluded at boot because of a hardware fault (LOG.md, 2026-11-20 and 2026-11-22) |
| Disks | two 238.5 GB NVMe SSDs. `nvme1n1`: Ubuntu root 87.9 GB + unmounted NTFS "Second drive" 149.5 GB. `nvme0n1`: Windows |

## Layout (`~/gpt-oss` on the ThinkPad)

| Path | What | In git |
|---|---|---|
| `start.sh`, `stop.sh` | start/stop `llama-server` on the Tailscale address, port 8080 | yes |
| `bench.py` | three fixed prompts, appends tokens/sec to `bench.csv` | yes |
| `bench.csv` | every benchmark row ever recorded | yes |
| `build.sh` | builds llama.cpp from source with native CPU flags | yes |
| `llama-b12554/` | prebuilt llama.cpp (CPU), the baseline binary | no |
| `src/`, `build/` | llama.cpp source at tag `b12554` and the native build | no |
| `models/` | GGUF files | no |
| `tools/` | RAM fault diagnostics (`cachecheck.py`, `badpages.py`, `memcheck.c`), `fetch-direct.sh` (verified download), `diffgguf.py` (diff two GGUFs by tensor), `apply-memmap.py` | yes |

## Rebuild from scratch

```bash
mkdir -p models
# prebuilt llama.cpp
curl -sL https://github.com/ggml-org/llama.cpp/releases/download/b12554/llama-b12554-bin-ubuntu-x64.tar.gz | tar xz
# model, 11.6 GB, written with direct I/O and checksum-verified
tools/fetch-direct.sh https://huggingface.co/unsloth/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-Q4_K_M.gguf models/gpt-oss-20b-Q4_K_M.gguf c27536640e410032865dc68781d80a08b98f8db5e93575919af8ccc0568aeb4f
./build.sh        # optional native build (needs gcc, uv)
```

## Daily use

```bash
./start.sh                               # defaults: BIN=prebuilt THREADS=6 CTX=4096
BIN=source THREADS=12 ./start.sh         # one changed setting per experiment
./bench.py <label>                       # e.g. ./bench.py baseline-prebuilt-t6
./stop.sh
tail -f server.log
```

From another machine on the tailnet:

```bash
curl http://<thinkpad-ip>:8080/v1/chat/completions -H "Content-Type: application/json" -d "{\"model\":\"gpt-oss-20b\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}]}"
```

## Rules for experiments

1. Change one thing, run `./bench.py <label>`, write the result and what you learned in `LOG.md`.
2. A speed number only counts alongside a quality check (the fixed question set, still to be built).
3. The hardware is fixed. No upgrades.
