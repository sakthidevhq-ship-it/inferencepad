# Log

Newest first. One entry per working session: what was done, what was measured, what was learned, what is next.

## 2026-11-20 (later still): bad RAM located

- `sudo tools/badpages.py <file>` maps each corrupting page to its physical address.
- 20 bad 4K pages in 5 clusters of 16 KB, all between `0x3ed250000` and `0x3effcffff` (a 46 MB window near
  15.7 GiB), all flipping bit 326 of the 64-byte line. Same frames on every pass.
- Memory: 2 x 8 GB DDR4 at 2400 MT/s, mismatched. Channel A is an unbranded `V01D4S88GB1G81G82400`, channel B
  a Samsung `M471A1G44AB0-CWE` (a 3200 part running at 2400). Machine is a ThinkPad E15 Gen 2.
- memtest86+ 8.00 is installed and already in the GRUB menu ("Memory test (mt86+x64)").
- Proposed fix, waiting for approval: add `memmap=128M$0x3ea000000` to `GRUB_CMDLINE_LINUX_DEFAULT`
  (excludes `0x3ea000000-0x3f1ffffff`), then reboot and rerun `badpages.py`.

## 2026-11-20 (later): first run, and a RAM fault

Done
- gpt-oss-20b answers questions through `llama-server` ("The capital of France is Paris.").
- Provisional baseline, prebuilt binary, 6 threads, `low-power` profile: about 8-11 tokens/sec generation,
  13-37 tokens/sec prompt processing (`bench.csv`, label `provisional-prebuilt-t6`).
- Wrote `tools/cachecheck.py`, `tools/memcheck.c`, `tools/fetch-direct.sh`.

Found: the ThinkPad has faulty RAM
- `sha256sum` of the unchanged model file gave a different answer on each run, and none matched Hugging Face.
- Reading the file straight from the SSD (`O_DIRECT`) is stable. Reading it through the RAM page cache is not:
  `tools/cachecheck.py` finds about 19 bad 4K pages out of 2.8 million, the same pages on every pass.
- Signature: always bit 6 of the byte at offset 0x28 within a 64-byte line, flipping either way, in a handful
  of 16 KB clusters. That is a memory fault, not a disk or download fault.
- `tools/memcheck.c` (uniform patterns over 11 GB) found nothing, so the fault is data-dependent or sits in
  pages that test did not get.
- The first download is also wrong on disk (direct-read sha256 `55df2caf...` vs expected `c2753664...`),
  because it passed through the page cache on its way to the SSD.

Consequences
- Any file written on this machine can be silently corrupted, not just models.
- Model weights in RAM carry a few flipped bits. Speed numbers are still valid; quality comparisons are not
  trustworthy until this is fixed.

Next
- Re-download with direct writes (`tools/fetch-direct.sh`), verify, replace the bad file.
- With sudo: find the physical addresses of the bad pages and exclude them at boot (`memmap=` in GRUB), or
  run memtest86+ from the boot menu to confirm and locate the faulty module.
- Then rerun the baseline for real.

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
