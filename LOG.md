# Log

Newest first. One entry per working session: what was done, what was measured, what was learned, what is next.

## 2026-11-20

Done
- Confirmed Tailscale SSH from the Mac to the ThinkPad.
- Freed disk: `~/code/tp/runs` 49 GB -> 3.9 GB (kept new results, per-run eval output and logs; removed copied
  code and unchanged baseline files, which are still in git in `~/code/pipeline-evals`). Root now has ~35 GB free.
- Installed prebuilt llama.cpp `b12554` (a rolling build from main; llama.cpp ships no other prebuilt binaries).
- Built the same version from source with native CPU flags (`build.sh`, output in `build/bin`).
- Downloading `gpt-oss-20b-Q4_K_M.gguf` (unsloth, 11.6 GB).
- Wrote `start.sh`, `stop.sh`, `bench.py`.

Learned
- Every gpt-oss-20b quantisation from 2-bit to 8-bit is 11.5-12.1 GB, so smaller quants save almost nothing.
- The ThinkPad is in the `low-power` platform profile and reports a 2.1 GHz max, while on AC with boost enabled.
- There are two SSDs, not one (see README).
- cmake is not installed system-wide; `uvx cmake` works without sudo.

Next
- Start the server, ask a few questions, record the baseline with `./bench.py baseline-prebuilt-t6`.
- Measure RAM read speed and SSD read speed.
- Mount "Second drive" (sudo) and download gpt-oss-120b (~63 GB, ~4.5 h at 4 MB/s).
