# Log

One entry per working session: what was done, what was measured, what was learned, what is next.
Order: 22 Nov and 20 Nov entries come first (newest first), then from 23 Nov onward entries are appended, oldest first. New entries go at the bottom.

## 2026-11-22 (memtest and CPU tests): the "bad" RAM holds data fine when the CPU writes it

- memtest86+ (user ran it from the boot menu): PASS banner after the first pass, 0 errors, 15.2 GB tested. 15.2 GB is all usable RAM (16 GB minus graphics and firmware), so it included the range Linux excludes.
- `tools/devmemtest.py` (root, via `/dev/mem`, only inside the excluded range): wrote model bytes, inverted model bytes, 00, FF, AA, 55 into the 210 known-bad pages and 210 control pages, 3 rounds, read back at 0 s, 2 s, 20 s, cached and uncached mappings. **0 mismatches.** Output: `diag/devmemtest-2026-11-22.txt`.
- `tools/devmemfill.py`: filled the whole excluded 640 MB with model bytes (each known-bad page holding the bytes it had when it was caught), reread at 0, 30, 150, 270 s; then the same inverted. **0 mismatching pages.** Output: `diag/devmemfill-2026-11-22.txt`.

So the memory cells in the "bad" zone store CPU-written data correctly, including the exact data that was seen corrupted. The 20 Nov `memcheck.c` run (CPU-written, found nothing) fits too.

What is established: corruption was seen only in page-cache pages, i.e. pages Linux manages and the SSD fills, and only at physical addresses 15.42 to 15.75 GiB. It persisted across passes because the page cache keeps the already-wrong copy.

Open explanations, none proven:
1. The SSD-to-RAM transfer goes wrong for those addresses (the SSD is the ESSENCORE drive that also dropped off the bus and caused the panic).
2. Something else writes into that memory while Linux uses it (another device), which would not happen while it is excluded.
3. A RAM fault that needs conditions these tests lack (heat, load, overall memory activity).

Experiment that would separate them (not run, needs a boot without the exclusion): with the zone back in use, fill RAM three ways and scan each: from the ESSENCORE SSD, from the other SSD (read-only), and from a CPU-written RAM disk.

### Same day, later: cold-start timeline for "What is your name" (`tools/timeline.sh`)

Model file evicted from the RAM cache first (no sudo needed: `posix_fadvise(DONTNEED)`), then start, then the same request twice.

| | default (repack) | `--no-repack` |
|---|---|---|
| Load, cold | 28.0 s | 9.9 s |
| SSD read during load | 15.0 GB | 11.1 GB |
| SSD written during load (swap) | 4.4 GB | 0 |
| Request 1: prompt, 71 tokens | 4.89 s (14.5 tok/s) | 2.11 s (33.6 tok/s) |
| Request 1: generation | 70 tokens, 5.87 s (11.7 tok/s) | 71 tokens, 5.71 s (12.3 tok/s) |
| Request 2: prompt | 1.77 s (40.2 tok/s) | 2.14 s (33.1 tok/s) |
| Request 2: generation | 5.62 s (12.3 tok/s) | 5.70 s (12.3 tok/s) |
| SSD read during request 2 | ~1 MB | ~0 MB |
| Free RAM at the end | 291 MB | 1,753 MB |

- With `--no-repack`, once loaded, generation does not touch the SSD at all.
- First SSD number: 11.1 GB in 9.9 s = about 1.1 GB/s sequential read (includes mapping overhead; measure properly in worklist step 1).
- Default mode writes 4.4 GB to the swap file on every cold load. That is SSD wear for nothing.
- Repack is about 20% faster on warm prompt processing (40 vs 33 tok/s); generation is the same.
- The two modes give different answers at temperature 0 ("...created by OpenAI." vs "...your AI assistant."). Same weights, different arithmetic order. Quality comparisons must not assume identical output across modes.
- Generation reads about 2.3 GB of weights per token; at 12.3 tok/s that is about 29 GB/s out of RAM (calculated, not measured).

### Same day, later still: first RAM-capped runs (`tools/memcap.sh`)

Hard RAM cap with `systemd-run --user --scope -p MemoryMax=...` (no sudo; the cap includes the file cache). `--no-repack`, 6 threads, "What is your name", 48 generated tokens, two requests each (second shown).

| RAM cap | Model file in RAM | Generation | Per token | SSD read during the request |
|---|---|---|---|---|
| 12 GB (fits) | 11.1 GB | 12.3 tok/s | 81 ms | 0 MB |
| 8 GB | 7.9 GB | 7.3 tok/s | 136 ms | 4.6 GB |
| 6 GB | 5.9 GB | 3.4 tok/s | 295 ms | 14.4 GB |
| 4 GB | 3.7 GB | 1.4 tok/s | 730 ms | 36.4 GB |

- This is the naive bigger-than-RAM baseline for 20b: the kernel decides what stays in RAM, llama.cpp does nothing clever.
- At 4 GB the file is 2.9x the RAM. For comparison gpt-oss-120b on this laptop is 4.5x.
- At 4 GB the SSD delivers about 36 GB for one short request, i.e. most of what each token needs is re-read every token.
- One prompt, short output: a first look, not a benchmark. Next: the same through `bench.py`, and more cap sizes.

### Same day, evening: per-step profile at a 4 GB cap

Added per-node timing to llama.cpp (`patches/apply_trace.py`, writes `patches/node-trace.patch`; off unless `GGML_NODE_TRACE=<file>` is set). The source build in `build/` now includes it. `tools/memcap.sh` with `OUT=<dir>` records a trace; `tools/profile.py <run> [baseline]` turns it into per-token, per-layer, per-step times and SSD reads.

Question: "What is difference between a GPU and FPGA?", source build, `--no-repack`, 6 threads, 700 generated tokens (hit the limit while still reasoning; no visible answer; reasoning text identical in both runs).

| | everything in RAM | 4 GB cap |
|---|---|---|
| Load | 9.7 s | 16.3 s |
| Prompt, 76 tokens | 2.2 s | 21.3 s (14.8 GB from SSD) |
| Generation, 700 tokens | 62.8 s, 11.1 tok/s | 490.9 s, 1.42 tok/s |
| Per token, median | 84 ms | 669 ms (min 177, max 1,814) |
| SSD read during generation | 0 | 324 GB, median 445 MB per token |

Generation time by step (in RAM -> 4 GB cap):
- Attention 13.0 s (22%) -> 22.3 s, 2.3 GB from SSD
- Router 1.4 s (2%) -> 2.4 s
- Experts 30.4 s (52%) -> 441.1 s (91%), 312 GB from SSD
- Output matrix 14.2 s (24%) -> 20.4 s, 2.6 GB from SSD

Findings:
- In RAM, the measured split (22 / 2 / 52 / 24 %) matches the split of bytes read per step (18 / 0 / 54 / 26 %). Supports "generation is limited by RAM read speed", does not prove it.
- Under the cap, 91% of the time is the expert step waiting on the SSD. The kernel keeps attention and the output matrix in RAM by itself, because every token uses them.
- A token needs about 1,270 MB of expert weights and reads a median 445 MB from the SSD, so roughly two thirds is found in RAM, although only about a quarter of all expert weights fit under the cap. First sign that expert usage is skewed (rough: reads include kernel read-ahead).
- Early layers read more from SSD than late ones (33 MB per token in layer 1, 11 MB in layer 24).
- Almost every layer of every token reads something from the SSD (99% of layer-token cells).
- Sustained SSD read rate during generation: about 660 MB/s.
- Not captured yet: which expert numbers were picked (worklist step 6).

## 2026-11-22 (fix 2): exclusion widened to 640 MB, rescan clean over 86% of usable RAM

- Boot setting changed from `memmap=128M$0x3ea000000` to `memmap=640M$0x3d0000000` with `tools/set-memmap.py` (replaces the old value, keeps the previous files as `.bak-prev`; untouched originals still in `.bak-ramfix`). Recovery, memtest and Windows entries unchanged.
- After reboot the kernel reserves `0x3d0000000-0x3f7ffffff` (15.25 to 15.87 GiB). Linux now has 13.73 GiB (was 14.2).
- `tools/badpages.py`, 3 passes: 0 bad pages. Model sha256 through the RAM cache: correct 3 times out of 3.
- New `tools/ramcover.py`: scans several files and reports how much physical RAM was actually compared. Clean model, corrupt copy, clean model again: **0 bad pages, 11.82 GiB of distinct physical RAM tested = 86% of what Linux can use**. Output in `diag/ramcover-2026-11-22.txt`.

Not covered by that scan:
- About 1.9 GiB that was in use by the system at the time, mostly between 3 and 7 GiB.
- The top 243 MiB (16.0 to 16.24 GiB), above the excluded range: essentially untested.
- It is one data pattern (the model's bytes), read once or twice. memtest86+ uses many patterns and all RAM, and is still worth running.

Lesson from the first fix: "0 bad pages" right after an exclusion only covers the pages the file landed on. Run `tools/ramcover.py` to see the coverage, and recheck the model checksum at the start of each session.

## 2026-11-22 (rescan): bad RAM mapped again, 53 clusters just below the excluded range

`sudo tools/badpages.py models/gpt-oss-20b-Q4_K_M.gguf 2`, full output in `diag/badpages-2026-11-22.txt`.

- 210 bad 4K pages in **53 clusters** (20 Nov: 20 pages in 5 clusters). 51 clusters are 4 pages (16 KB), 2 are 3 pages. 207 of 210 pages failed in both passes.
- All between `0x3dac70000` and `0x3e9e83000` (15.42 to 15.65 GiB). None inside the excluded range `0x3ea000000-0x3f1ffffff`, which starts right above.
- Always bit 6 of a byte, at one of three byte positions in the 64-byte line: `0x28` (26 clusters, the one seen on 20 Nov), `0x20` (14), `0x30` (13).
- Median gap between clusters 2.9 MB.

Reading: one faulty zone from about 15.4 GiB upward, of which the 20 Nov scan caught only the top part. With that part excluded, the file's pages now land in the part below it.
Limits: the scan only tests RAM the model file happens to occupy (11.6 of 14.4 GB), so the lower edge at 15.42 GiB is "lowest seen", not proven. Above `0x3f2000000` is untested too.

Options: (a) memtest86+ for a full map, (b) widen the exclusion downward as a stopgap, e.g. `0x3d0000000-0x3f7ffffff` (640 MB). Neither done yet.

## 2026-11-22 (after the panic): bad RAM is back, 10x worse, outside the excluded region

Found while verifying the model after the crash. The exclusion `memmap=128M$0x3ea000000` is still active (kernel log confirms the range is reserved).

- Model file on the SSD is fine: direct-read sha256 = `c2753664...` (correct).
- Through the RAM cache it is wrong and unstable again: `e2c4dc9a...`, `d139a6a2...`, `25c5f6fa...` on three reads.
- `tools/cachecheck.py`, pass 3: **204 bad 4K pages** out of 2,838,076 (it was about 19 before the exclusion, 0 right after it).
- Same signature as before: always bit 6 (`0x40`) flipped, both directions, in groups of 4 pages (16 KB). New: the byte position within the 64-byte line now varies between groups (`0x20`, `0x28`, `0x30` seen), not only `0x28`.
- Physical addresses not yet known (needs `tools/badpages.py` as root).

What it means:
- Excluding one 128 MB range is not enough. The fault covers more memory than was mapped on 20 Nov, or it is growing, or it depends on conditions (temperature, which boot).
- Every result since the last clean check is suspect for correctness (speed numbers are fine). Files written on the machine can be silently corrupted. `git fsck` passes today.
- memtest86+ is now the next step, before any more experiments.
- Link to the 01:12 panic: not shown. The panic record shows the SSD vanishing from the bus, which is not what a flipped bit looks like. But two separate hardware faults on one laptop is a reason to keep a common cause (power, board) in mind.

## 2026-11-22 (later): kernel panic at 01:12, caused by the Ubuntu SSD dropping out

What happened (from the saved panic record in `/var/lib/systemd/pstore/1795290159/`, root-only):
- 01:12:43: `nvme: controller is down; will reset: CSTS=0xffffffff`, then `Unable to change power state from D3cold to D0, device inaccessible`, then `Disabling device after reset failure`.
- The device is PCI `0000:04:00.0`, the ESSENCORE SSD that holds Ubuntu (root and swap). With the disk gone: ext4 journal aborted, root remounted read-only, swap read errors, services crashed, panic.
- The kernel's own hint: "Does your device have a faulty power saving mode enabled? Try nvme_core.default_ps_max_latency_us=0 pcie_aspm=off pcie_port_pm=off".

Was it our runs? No sign of it:
- llama-server was stopped at 00:28. Last SSH command at 00:44. The machine then sat idle (load 0.1, 4.5% memory used, 215 MB swap) for 28 minutes before the SSD dropped.
- No memory, CPU or temperature errors in the log. Nothing about the excluded RAM region.
- An idle SSD failing to wake from a low-power state is a known NVMe power-saving problem, and idle is exactly when it would show.

Checked after reboot: repo clean, model checksum still matches.

Not done (needs a go-ahead, it is a boot setting): add `nvme_core.default_ps_max_latency_us=0` to the kernel command line to stop the SSD entering deep power-saving states. Also not done: read the SSD's health counters (needs `nvme-cli` or `smartmontools`, and sudo).

Note: disk names swapped between boots. In the crashed boot the Ubuntu SSD was `nvme0`; now it is `nvme1`. Always identify disks by model or PCI address, not by name.

## 2026-11-22: how llama-server holds the weights (it is not a plain memory-map)

Question: is the whole file pulled into RAM at load, and where do the weights live?

Measured with `tools/loadcheck.sh`, `tools/smaps.py`, `tools/memrun.sh` (prebuilt b12554, 6 threads).

Default settings:
- llama.cpp "repacks" the expert weights: all 72 MXFP4 tensors (9,833 MiB) are copied into the server's own private memory in a rearranged layout (`CPU_REPACK` buffer). Only 977 MiB (attention, embeddings, output matrix) is used straight from the mapped file.
- So the server holds a ~10 GB private copy, and the file's pages are also in the page cache while it loads. Together that is more than 14 GB.
- Result: the machine swaps. After load, about 3 GB of the private copy was already in swap; after two requests 2 GB of swap was in use and free RAM was under 200 MB.
- First request after load: prompt at 10-12 tok/s instead of ~37, because parts of the private copy are being pulled back from swap.

With `--no-repack`:
- The whole 11,074 MiB file is mapped and fully in RAM right after load (so yes: with plain mmap the whole file is read at load, not on first use).
- No private copy (about 200 MiB of private memory in total), no swap, 1.9 GB free RAM.
- Generation: 12.0 / 12.2 tok/s vs 11.3 / 12.2 with repack. Prompt: 24.7 / 33.4 vs 10.0 / 39.8.
- Two requests each, not a benchmark. To do: run `bench.py` for both, several times.

What this changes:
- The baseline `baseline-prebuilt-t6` was measured with repack on, on a machine that was swapping.
- Private (repacked) memory can only be pushed out to swap; mapped file pages can simply be dropped and re-read. For bigger-than-RAM models repack is almost certainly the wrong mode, so RAM-capped experiments should use `--no-repack`.
- Corrects what I said earlier ("weights are never copied").

Also added: `tools/ggufmap.py` (what is in the file, by tensor kind). 87% of the file is expert weights; one generated token reads about 2.3 GB (4 of 32 experts per layer, plus attention and the output matrix).

## 2026-11-20 (end of day): RAM fault fixed, real baseline

Done
- Added `memmap=128M$0x3ea000000` to the normal Ubuntu boot entries (`tools/apply-memmap.py`; backups at
  `/etc/default/grub.bak-ramfix` and `/boot/grub/grub.cfg.bak-ramfix`). Recovery entries and Windows untouched.
- Rebooted. Kernel log shows `[mem 0x3ea000000-0x3f1ffffff] device reserved`.
- Re-downloaded the model with direct writes; sha256 matches Hugging Face (`c2753664...`).
- After the fix: three cached-read checksums all match, and `tools/cachecheck.py` finds 0 bad pages in 4 passes.
- Kept the first download as `models/gpt-oss-20b-Q4_K_M.corrupt.gguf` for the bit-flip experiment.

Baseline (`bench.csv`, label `baseline-prebuilt-t6`): prebuilt b12554, 6 threads, 4096 context
- Generation: 10.1-11.8 tokens/sec.
- Prompt processing: about 37 tokens/sec warm; 4.8 on the first request while the model pages in.
- The platform profile read `performance` after the reboot (it was `low-power` before), yet generation speed
  is the same as the provisional run. So the profile is not the easy win I guessed, or it is not what limits
  the CPU. To check properly.

Damage in the corrupt file (`diag/corrupt-diff.txt`, from `tools/diffgguf.py`)
- 54 flipped bits, every one bit 6 of byte 0x28 in its 64-byte line. All in the last layer, block 23:
  - `blk.23.ffn_gate_exps.weight`, expert 12 of 32: 13 bits
  - `blk.23.ffn_up_exps.weight`, expert 2: 14 bits; expert 3: 27 bits
- Each expert is 4.4 MB in these tensors (MXFP4, ggml type 39).

Still open
- memtest86+ from the boot menu (needs someone at the laptop) to confirm the fault and see whether more bad
  regions exist outside the 128 MB that is now excluded.
- Windows still uses the faulty region.

Next
- Measure RAM read speed and SSD read speed.
- Thread count sweep, native build vs prebuilt.
- Mount "Second drive" and download gpt-oss-120b with `tools/fetch-direct.sh`.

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

## 2026-11-23: which experts each token used, and what was in RAM (4 GB cap)

Added a second tracing layer (`patches/apply_residency.py`, run after `patches/apply_trace.py`). For every step that
multiplies by a weight matrix it logs the router's picks and how much of the weight was in RAM just before and just
after the step (`mincore`, other threads held at a barrier while it looks). `tools/experts.py <run dir>` turns that into
`picks.tsv` (token, layer, expert, state, MB loaded, tokens since last pick), `weights.tsv` and `experts.json`.
This covers worklist step 6 (router picks).

Run: "What is difference between a GPU and FPGA?", 700 tokens, source build, `--no-repack`.
`prof/p1-4g-experts/` (4 GB cap) and `prof/p1-nocap-experts/` (in RAM). Chart: `prof/p1-4g-experts/experts.png`.

- Expert picks are identical in the capped and in-RAM runs (67,104 picks compared), and so is the text. The cap only changes speed.
- Experts at 4 GB, state just before use: 36% fully in RAM, 50% partly, 14% not at all. By bytes, 67% was already in RAM; 405 MB per token had to be pulled in.
- Attention, router and output weights: 99%+ of their bytes already in RAM. They are used every token, so Linux keeps them. About 1.0 GB of the 4 GB.
- What decides whether an expert is in RAM is how recently the layer used it: picked for the previous token 71% full; 3-4 tokens ago 6% full; 5 or more tokens ago never full. The leftover ~2.8 GB holds a bit over 2 tokens' worth of experts (1,211 MB per token).
- "Partly in RAM" is the commonest state because Linux evicts 4 KiB pages, not whole experts.
- Usage is skewed: of 768 experts, 66 were never picked; the most used quarter (192) covers 67% of picks, the most used half 91%. Middle layers are most skewed (layer 13: 4 experts cover 62% of picks), layer 1 least (26%).
- 42% of picks repeat an expert the same layer used for the previous token.
- The prompt's 76 tokens ran as 3 batches of 61, 11 and 4 tokens. The last layer's experts are skipped for batches that don't need to predict a token.
- Today's text differs from the 22 Nov runs at temperature 0 with the same seed. Likely cause, not verified: the chat wrapping contains the current date.
- Cost of the extra logging: in-RAM generation 9.9 tok/s vs 11.1 with timing only. 4 GB: 1.31 vs 1.42 tok/s. Load took 24-27 s vs 10-16 s yesterday; not investigated (machine had been rebooted an hour before).

Idea this points to (worklist step 9): the most used quarter of experts is 192 x 13.2 MB = 2.5 GB, which fits in the room left
under the cap. Pinning them would make about 67% of picks fully in RAM instead of 36%. Caveat: "most used" was measured on this
same response; it has to be tested with experts ranked on other prompts.

## 2026-11-25: replaying the pick trace through cache policies (`tools/replay.py`)

`tools/replay.py <run dir> [slots]` replays `picks.tsv` through a cache of whole experts and estimates tokens/sec with
token time = 101 ms + missed MB x 1.45 ms (both numbers from the 23 Nov runs). 216 slots = 2,851 MB = the room experts had under the 4 GB cap.

Check of the model: plain "keep the most recently used" on whole experts gives 379 MB/token missed; Linux really loaded 405 MB/token.

| Policy (4 GB cap, P1 run (short explanation prompt)) | Picks missed | MB/token | Est. tok/s |
|---|---|---|---|
| Measured (Linux, 4 KiB pages) | | 405 | 1.45 est., 1.31 real |
| Most recently used, whole experts | 29.9% | 379 | 1.54 |
| Pin the most used (ranked with hindsight) | 28.3% | 358 | 1.61 |
| Pin half (hindsight) + recently used for the rest | 26.8% | 340 | 1.68 |
| Recency + frequency (the rule in llama.cpp's GPU expert cache) | 24.4% | 310 | 1.82 |
| Best possible, knows the future | 16.0% | 203 | 2.53 |

With 300 slots (about a 5 GB cap): recently used 2.47 tok/s, recency + frequency 2.79.

CORRECTION to the 23 Nov entry: "pinning the most used quarter would make about 67% of picks fully in RAM instead of 36%" compared
the wrong numbers. By bytes Linux already had 67% in RAM. Pinning the most used experts gains about 5-10%, not a doubling.
At this cap no caching rule can do better than about 2.5 tok/s; a token needs 96 experts and only 216 fit, and 4 tokens touch 215 distinct ones.
Bigger wins have to come from needing fewer bytes per token (prefetch does not reduce bytes, only hides the wait) or from changing the picks (cache-aware routing).

Limits of the replay: one response; whole experts only (no read-ahead, no partial pages); cannot judge prefetch, file layout, or anything that changes the picks.

## 2026-11-25: router scores, 10-prompt baseline, first cache-aware routing test

New in the patch (`patches/apply_residency.py`): `S` lines with all 32 router scores per layer and token, and an optional routing
policy. `GGML_ROUTE_MARGIN=<m>`: if a picked expert has under half its bytes in RAM, take the best-scoring unpicked expert that is
at least 95% in RAM, provided its score is within m of the one it replaces. Swaps are logged as `X` lines. This changes the output.
New tools: `prompts/set1.txt` (10 prompts), `tools/suite.sh` (run prompts through one server), `tools/sweep.sh`, `tools/compare.py`.

Baseline, 10 prompts, model in RAM (`prof/suite/base-ram/`, 400-token limit): 9.7-9.9 tok/s. Prompts 1, 2, 4, 9 hit the limit while reasoning; 3, 5, 6, 7, 8, 10 finished.
Router scores: the 5th expert is within 0.1 of the 4th in 58% of cases, within 0.25 in 87%, within 0.5 in 98%. Best to worst spread is about 3.1.

First routing test: prompt 6 ("Compute 17 x 23 - 144 / 12. Show the steps briefly."), 4 GB cap, fresh server each time.

| Setting | Tokens | tok/s | MB loaded/token | Picks swapped | Answer |
|---|---|---|---|---|---|
| In RAM | 179 | 9.72 | 0 | 0% | 379, correct |
| 4 GB, normal routing | 179 | 1.31 | 456 | 0% | identical text |
| 4 GB, margin 0.1 | 179 | 1.21 | 397 | 3.9% | identical text |
| 4 GB, margin 0.5 | 111 | 1.74 | 204 | 17.3% | 379, correct, shorter wording and shorter reasoning |

- Margin 0.5 halves the SSD reads and is 33% faster per token on this one prompt, with a correct answer. One prompt only.
- Margin 0.1 read less but ran slower. Likely the cost of the check itself: it asks Linux about every expert of the layer (72 `mincore` calls of 141 MB per token). Not measured separately. It can be made much cheaper.
- An earlier run of this sweep on prompts 3, 5, 6, 7 at normal routing gave 1.31-1.37 tok/s (stopped to do the single-prompt test).

Outage: the ThinkPad went down at about 08:33 a few seconds into an uncapped run. Journal just stops, no panic record, cause unknown.
Model checksum fine afterwards. `tools/compare.py`, copied minutes before, came back as a file of zero bytes (unflushed write) and was committed like that in 0f77c62; restored.
The SSD power-saving kernel options discussed on 22 Nov are not on the boot line.

- Time per token (tools/where.py), prompt 6 at 4 GB: normal 765 ms (experts 663, outside the steps 37); margin 0.1: 830 ms (experts 567, outside 207); margin 0.5: 576 ms (experts 332, outside 184). The routing check costs about 150-170 ms per token as written. Without it margin 0.5 would be roughly 2.3-2.4 tok/s (estimate).

## 2026-11-25: logger moved out of the measurement

Problem: the routing check asked Linux about 72 whole tensors every token (~150-170 ms), the exact before/after check cost
~20 ms/token plus a barrier per weight step, and the trace file was charged to the capped cgroup.

Changes
- `tools/ramwatch.py`: separate process, outside the cap. Maps the GGUF, runs mincore over the 72 expert tensors in a loop,
  writes percent-in-RAM per layer x expert to `/dev/shm/expert-ram` (768 bytes) and a timeline to `prof/suite/<run>/ram.bin`
  (not in git). One sweep is 125-250 ms of one core (kernel cost ~70 ns/page; cachestat() is no faster).
- patch: exact B/A lines only with `GGML_TRACE_RES=1` (suite: `EXACT=1`); P lines always; routing reads `GGML_ROUTE_RAMFILE`;
  the barrier at the router step only when a margin is set.
- `tools/suite.sh`: trace goes through a FIFO to `cat` outside the scope; starts/stops ramwatch.
- `tools/experts.py`: without B/A lines, state of a pick = last ramwatch sample of that layer before the step
  (step time estimated as run start + step durations).

Prompt 6 ("17 x 23 - 144 / 12"), per generated token (tools/where.py):

| run | tok/s | wall ms | experts | outside steps | SSD MB |
|---|---|---|---|---|---|
| light-ram (12G) | 10.93 | 92 | 44 | 4 | 0 |
| light-4G-m0 | 1.37 | 734 | 671 | 5 | 505 |
| exact-4G-m0 (EXACT=1) | 1.31 | 763 | 665 | 34 | 501 |
| light-4G-m0.5 | 2.51 | 401 | 339 | 5 | 229 |

Old logger, same prompt: normal 1.31 (outside 37 ms), margin 0.5 1.74 (outside 184 ms), in RAM 9.7-9.9.
Margin 0.5: 113 tokens, 17.0% of picks swapped, mean score given up 0.21, answer 379 correct.
Sampled vs exact state before use (same picks, separate runs): full 37.0 / partial 45.4 / none 17.6 vs 33.5 / 50.5 / 16.0;
median sample age 142 ms, so the sampled view is a little optimistic.
Not measured: a run with no trace and no watcher on this build (earlier build: 12.3 tok/s in RAM with no logging).

## 2026-11-25: one view of the current numbers (CPU time and stall time added)

- `tools/cgwatch.py`: samples the capped group from outside, 10x/s: cpu.stat (total/user/system), memory.pressure, io.pressure -> `prof/suite/<run>/cg.tsv`.
- `tools/summary.py <baseline pNN> <pNN>... [--json f]`: table with runs as columns, generation window only. `tools/viewpng.py` makes the HTML for the image.
- Runs view-ram (12G), view-4G-m0, view-4G-m0.5, prompt 6; table in `prof/suite/view-summary.json`, image `prof/suite/view-summary.png`.

| | in RAM | 4G normal | 4G margin 0.5 |
|---|---|---|---|
| tok/s | 11.66 | 1.37 | 2.50 |
| output tokens | 179 | 179 | 124 |
| ms per token (expert steps) | 86 (43) | 732 (668) | 399 (336) |
| share of 6 threads on CPU | 100% | 46% | 53% |
| CPU ms per token: user / system | 510 / 3 | 774 / 1237 | 680 / 590 |
| PSI full: memory / io | 0 / 0 | 19% / 49% | 18% / 41% |
| SSD MB per token | 0 | 500 | 224 |
| experts full / partial / none (of 96, sampled) | 96/0/0 | 35/44/17 | 63/26/7 |

Finding: capped runs are not mostly idle. Kernel CPU is 1237 ms/token (about 2.5 ms per MB read), more than the user time.
User time also rises 510 -> 774 ms; cause not checked (threads spinning at barriers while one waits is a guess).
PSI some == full in these runs. Margin 0.5 is not repeatable token for token (113, 113, 124 tokens over three runs).

Naming (25 Nov 2026): runs are named by test prompt number, P1 to P10 (prompts/set1.txt, short labels in prompts/set1.labels). The folders that were called gpu-fpga-* are now p1-*: P1 is the question "What is the difference between a GPU and an FPGA?", used only as a test question.

## 2026-11-25: all 10 prompts on three profiles

Note (1 Dec): this entry and the next describe the same run. Where they differ, the later reading stands: margin 0.5 changed the text on all 10 prompts (P2 and P4 only looked the same because both answers were empty), speedup per prompt was 1.45x to 1.83x, prompt processing 28-37 s.

Suites `prof/suite/all-ram` (12G cap), `all-4G-m0`, `all-4G-m0.5`; 400 max tokens; `tools/matrix.py` -> `prof/suite/all-matrix.json`, `prof/suite/all-answers.md`.

| profile | tokens | gen s | tok/s | CPU model ms/tok | CPU Linux ms/tok | threads busy | SSD stall | SSD MB/tok | full of 96 | swapped |
|---|---|---|---|---|---|---|---|---|---|---|
| in RAM | 2679 | 240 | 11.18 | 535 | 3 | 100% | 0% | 0 | 96 | 0 |
| 4G normal | 2679 | 2048 | 1.31 | 811 | 1343 | 47% | 47% | 510 | 37 | 0 |
| 4G margin 0.5 | 2329 | 1078 | 2.16 | 747 | 759 | 55% | 40% | 247 | 58 | 16.0% |

Per prompt tok/s, normal -> margin 0.5: P1 1.36 -> 2.06, P2 1.25 -> 2.27, P3 1.31 -> 2.24, P4 1.62 -> 2.91, P5 1.33 -> 2.16,
P6 1.28 -> 2.34, P7 1.34 -> 1.94, P8 1.18 -> 1.95, P9 1.20 -> 1.85, P10 1.17 -> 1.81.
4G normal text identical to in RAM on all 10. Margin 0.5 answers read by hand: P3, P5, P6, P7, P8, P9, P10 correct with different
wording (P3 uses the F(0)=0 convention and drops the error for n<=0; P5 fixes the baseline "Neptun"); P1 says FPGAs have "higher latency"
(baseline: lower) = one factual slip. P2 and P4 have empty content on every profile (400 tokens used up in reasoning), so "same" there means nothing.
Prompt processing at 4G: 28-32 s for 84-121 tokens (about 3 s in RAM).

## 2026-11-25: all 10 prompts on three profiles; how well a stand-in run predicts the exact picks

Runs `prof/suite/all-ram` (12G), `all-4G-m0`, `all-4G-m0.5`; 400-token limit; table `tools/matrix.py`, data `prof/suite/all-matrix.json`, answers `prof/suite/all-answers.md`.

| profile | tokens | tok/s | CPU ms/token model / Linux | threads busy | SSD stall | SSD MB/token | experts fully in RAM (of 96) | swapped |
|---|---|---|---|---|---|---|---|---|
| in RAM | 2679 | 11.18 | 535 / 3 | 100% | 0% | 0 | 96 | 0 |
| 4G normal | 2679 | 1.31 | 811 / 1343 | 47% | 47% | 510 | 37 | 0 |
| 4G margin 0.5 | 2329 | 2.16 | 747 / 759 | 55% | 40% | 247 | 58 | 16.0% |

Per prompt at 4G: normal 1.17-1.62 tok/s, margin 0.5 1.81-2.91 (1.5x to 1.8x on every prompt). P4 translation is fastest in both.
4G normal gives the same text as in RAM on all 10. Margin 0.5 changes the text on 8; P2 and P4 show "same" only because
both were cut off at 400 tokens while still reasoning (empty answer), so that says nothing. Answers not graded yet.
Prompt processing at 4G: 28-37 s for 83-121 tokens (about 3 s in RAM).

Pick agreement (`tools/agree.py all-4G-m0 all-4G-m0.5`): over the 222 generated tokens where both runs still had the same text,
94.8% of the experts the router wanted in the margin-0.5 run (before swapping) are the ones the exact run used
(92-98% by layer, flat across token position), although 16% of picks had been swapped. Every layer matched on only 8 of 222 tokens.
So a run on stand-in experts predicts the exact run's experts well. Control: all-ram vs all-4G-m0 agree 100%.

Code note: `ggml_compute_forward_mul_mat_id` walks the picked experts in expert-number order and all threads work on the same
expert together. It does not do in-RAM experts first, and reordering alone would not overlap anything: someone has to ask for
the missing expert early.

## 2026-11-25: SSD ceiling with direct reads (`tools/ssdceil.py`)

Random pieces of the model file, O_DIRECT, 1.5 GB per test, nothing else running. MB/s by threads 1 / 2 / 4 / 8 / 12:
- 4.4 MB pieces (one expert slice): 668 / 780 / 717 / 620 / 668
- 1 MB pieces: 499 / 645 / 743 / 912 / 888
- 128 KB pieces (current read-ahead size): 211 / 453 / 682 / 688 / 668

4G normal runs read 510 MB/token in ~0.76 s = ~670 MB/s, so generation at 4 GB is already at the SSD ceiling (~700-900 MB/s).
Parallel or larger reads cannot speed loading up; only fewer MB per token can. Estimate with 750 MB/s + 90 ms compute:
LRU on whole experts (379 MB/token in replay) ~1.7 tok/s, CRF (310 MB) ~2.0, Belady (203 MB) ~2.8. Not measured.
Also: `ulimit -l` is 8 MB, so pinning with mlock is not available without raising limits (sudo); THP is madvise-only.

## 2026-11-25: expert pool v1 (`patches/apply_pool.py`)

Own memory pool for expert slices inside ggml: `GGML_EXPERT_POOL_MB=<n>` (suite: `POOL=<n>`). Slots of 4.21 MB (one slice of
gate/up/down), anonymous memory with MADV_HUGEPAGE, O_DIRECT pread from the GGUF (file offset found via /proc/self/maps), LRU on slices,
slices needed by the current step are never evicted. Thread 0 assigns slots before the barrier in `ggml_compute_forward_mul_mat_id`,
then all threads share the reads, second barrier, then the maths reads from the slots (`ggml_xpool_ptr`, also used by tiled.cpp).
Trace: `M 0 <tensor> <ids in pool> <ids loaded> <us>`; `tools/experts.py` uses it as the exact state. `tools/cgwatch.py` now also logs anon/file bytes.

P6, 179 tokens, text identical to in RAM in every run:

| run | tok/s | ms/token | Linux CPU ms/token | SSD MB/token | picks in pool / loaded (of 96) | prompt s | anon / file MB |
|---|---|---|---|---|---|---|---|
| all-4G-m0 (Linux page cache) | 1.28 | 783 | 1345 | 523 | 34 full, 44 partial, 18 none | 30.2 | - |
| pool 2600, thread 0 reads alone | 2.09 | 479 | 18 | 481 | 58 / 38 | 15.3 | 2836 / 1229 |
| pool 2600, all threads read | 2.13 | 471 | 31 | 483 | 58 / 38 | 16.2 | 2836 / 1228 |
| pool 2800, all threads read | 2.35 | 426 | 27 | 421 | 63 / 33 | 15.2 | 3034 / 1030 |
| pool 2600 under a 12G cap (control) | 1.88 | 533 | 21 | 481 | 58 / 38 | 18.8 | 2836 / 9039 |

Read speed inside the pool (from M lines): 1231 MB/s with one reader, 1293 MB/s with six.
CORRECTION: the "SSD ceiling" entry above (620-910 MB/s, "generation is already at the ceiling") was wrong. `tools/ssdceil.py` under-measures
(likely Python overhead / 4 KiB buffer pages; not investigated). Real ceiling for 4.2 MB direct reads is about 1.3 GB/s.
Non-pool memory of the server is about 236 MB; attention+output+router need about 1 GB of file cache, so 2800 MB is near the largest pool at 4 GB.
User CPU is 1.6-1.9 s/token with the pool: threads spin at the barrier while reads are in flight (not real work).
Not explained: the 12G control is slower than the 4G run with the same pool.

## 2026-11-25: benchmark setup is now 2 cores / 4 threads + 4 GB

Decision (Sakthi). `tools/suite.sh` defaults: `CPUS=0-3 THREADS=4` -> server under `taskset -c 0-3` (cores 0 and 1 with their siblings, one L3), `-t 4`;
ramwatch, cgwatch and the trace writer under `taskset -c 6-11`. Old setup: `CPUS=all THREADS=6`. meta.txt records cpus and threads.
cpuset is not delegated to the user, hence taskset. Not a true 2-core machine: kernel threads and interrupts can still use other cores,
and turbo frequency is higher with fewer active cores.

P6, 179 tokens, same text in every run:

| run | tok/s | ms/token | CPU ms/token user / system | SSD stall | SSD MB/token |
|---|---|---|---|---|---|
| env-ram-t4 (12G) | 9.29 | 108 | 428 / 2 | 0% | 0 |
| env-ram-t2 (12G, 2 threads) | 8.47 | 118 | 233 / 2 | 0% | 0 |
| env-4G-linux | 1.09 | 921 | 596 / 1000 | 55% | 506 |
| env-4G-pool2800 | 2.20 | 456 | 1067 / 24 | 37% | 420 |

For comparison, 6 threads unpinned: in RAM 10.5-11.7, 4G Linux 1.28-1.37, pool 2800 2.35.
4 threads on 2 cores is only 10% faster than 2 threads in RAM, for almost twice the CPU time.

## 2026-11-26: focus box for 20b fixed; worklist status written down

Decision (Sakthi): for gpt-oss-20b the box we focus on is 2 cores / 4 threads + 4 GB RAM. All 20b experiments are run and judged there
(`tools/suite.sh` defaults, cap `4G`); in-RAM runs are the reference only. Earlier 6-thread unpinned numbers are not comparable.
No new runs today. Status of every worklist step and backlog item is now in `PLAN.md` under "20b worklist" (status on 26 Nov 2026).
Next: all 10 prompts in the focus box (in RAM, 4 GB Linux, 4 GB pool).

## 2026-11-26: more experts per token (4 vs 6 vs 8), in RAM

Sakthi's idea: experts already in RAM could be used for a token even if the router did not pick them. First check: does using more than 4 hurt or help at all?
Setup: focus box CPU (CPUS=0-3, 4 threads), 12G cap (in RAM), all 10 prompts, 1000-token limit, `--override-kv gpt-oss.expert_used_count=int:6|8`.
Runs `prof/suite/k4-ram`, `k6-ram`, `k8-ram`; answers side by side in `prof/suite/k-answers.md`.

| experts per token | tok/s | CPU ms/token |
|---|---|---|
| 4 | 8.71 | 458 |
| 6 | 6.60 | 604 |
| 8 | 5.33 | 749 |

Answers read by Claude: correct in all three settings on the 9 prompts that finished (P1-P3, P5-P10). Wording differs.
Small differences: P3 code lost its code fence at 6 and 8 and took 390 / 555 tokens against 124; P9 at 8 says LIMIT works in SQL Server (it does not).
P4 (Hindi translation) never answers in any setting: 1000 tokens of reasoning, cut off. That is a baseline problem, not caused by this change.
Reading: no visible gain and no visible damage; these prompts are too easy to show a reasoning gain. Cost in RAM is 24% / 39% of speed.
The extra experts are not a rounding error: experts beyond the first 4 carry 22.7% of the blend at 6 and 35.7% at 8 (softmax over the picked scores, all layers and tokens).

## 2026-11-27: three sessions collated; review saved; STATUS.md added

No runs today; the ThinkPad was offline, so this was committed on the Mac clone.
- New `STATUS.md`: one page with where things stand, the numbers that matter, what is and is not established, ordered next steps and open decisions.
- New `docs/review-2026-11-26.md`: the independent review from the "InferencePad 0" session, which had not been saved anywhere. Holds the feasibility formulas, the replay at 16% and 10% cache sizes (LRU 46% and 17%), V4 Flash quant sizes and the reading list.
- `PLAN.md`: the "more than 4 experts per token" backlog row now shows the 26 Nov result.
Next: STATUS.md, "Next steps", from item 1.

## 2026-12-01: threads re-read in full; docs restructured

The 27 Nov collation was made from summaries and missed most of what Sakthi said in their own words. Three subagents re-read the three threads end to end and listed the gaps. No runs.

- STATUS.md rewritten: goal and success criteria (including "validate being able to run with mem at 10%"), the two directions with Sakthi's sentence and the review's two conditions, the model with `h*` for 1 and 2 tok/s as ranges, ceiling / floor wording, next steps as implement / learn pairs, a fuller decisions list, and a table saying where each kind of thing gets filed.
- New: docs/reading.md (all reading, with what we already have against what each adds), docs/how-it-works.md (the explanations asked for on 21-22 Nov), docs/questions.md (Sakthi's questions and ideas with answers and status).
- README.md: patched build, how to run an experiment, tools table, rules learned along the way, how we work.
- PLAN.md: stale rows corrected, untested narrower versions of ideas spelled out, new backlog rows.

Corrections to earlier entries and pages:
- "91% of generation time is waiting on the SSD" was wrong. 91% is the whole expert step. At 4 GB on Linux, thread time split about 12-18% model maths, 28% Linux page handling, 54% waiting on reads (25 Nov).
- The 25 Nov entry "no caching rule can beat about 2.5 tok/s" was a bound under one cost model. The pool reached 2.35 with LRU by removing Linux page handling that the model had assumed.
- The 27 Nov STATUS said capped 20b was "82% wait, 18% compute". The 18% is compute as a share of a 0.5 s budget, not of a real capped token.
- Memory bandwidth appears as 25.8 GB/s (11.2 tok/s x 2.3 GB) and about 29 GB/s (12.3 tok/s). Both are calculated; neither is measured.

Small-cache replay (run offline on 26 Nov by the review, scripts lost): all ten 4 GB traces through `tools/replay.py` at 216, 123 and 77 slots; depth-matched sizes work out to about 509 slots (120b) and 403 slots (V4 Flash) on 20b. The reuse-distance curve (42% / 69% / 84% / 91% within 1 / 4 / 8 / 16 tokens) has no script in the repo.

Numbers from the threads not logged before:
- Full uncapped P1 answer (22 Nov): 2,068 tokens in 209 s, 101 ms per token against 90 ms over the first 700. Data in `prof/p1-full-nocap/`.
- First routing smoke test (25 Nov), 12 tokens at 4 GB: 44% of picks swapped, 405 to 94 MB read per token, 1.66 against 1.14 tok/s.
- Router score gap: typically 0.68 between the 1st and 4th pick, 3.11 between the 1st and 32nd.
- In RAM, attention is 18 ms of an 87 ms token, experts 43 ms, output layer 21 ms. At 4 GB attention is 30 ms of 733 ms.
- About 128,000 page faults per token at 4 GB on Linux (500 MB in 4 KB pages).

## 2026-12-06: prompt set fixed (date pinned, P4 reworded); housecleaning; noise-floor queue started

Step 1 of STATUS.md "Next steps". All checks in RAM, focus-box CPU setup (cores 0-3, 4 threads, 12G cap).

- The date changes the text: P6 run today with the model's own template differs from `k4-ram` (26 Nov), same token count (179).
- Fix: `prompts/template-20b-2026-11-26.jinja` is the template read from the running server (`/props`) with one change, `strftime_now("%Y-%m-%d")` -> `"2026-11-26"`. `tools/suite.sh` passes it with `--chat-template-file` by default (`TEMPLATE=model` for the old behaviour).
  Check: with it, P1, P3, P5 and P6 give exactly the `k4-ram` answer and reasoning (343, 124, 139, 179 tokens). So runs from now on can be compared with each other and with `k4-ram`.
- P4 (Hindi translation) was not short of tokens. Its reasoning ends in one phrase repeated without end ("यात्रा पर हैं" or "यात्रा पर हैं" or ...), so no cap would have produced an answer.
  Tried at 1,000 tokens: the same sentence with "Give only the translation." answers in 258 tokens; a shorter Hindi sentence answers in 198; French answers in 352; Spanish gets stuck the same way.
  Taken: the first (`prompts/set2.txt`, now the suite default; `set1.txt` kept for the old runs). The other nine prompts are unchanged.
- P2 answered once the cap was 1,000 (734 tokens in `k4-ram`); default cap is now 1,000. Longest answer in the set is P2.
- Speed today is lower than on 26 Nov in the same setup: P4+P6 smoke run 7.9 tok/s, `k4-ram` 8.7-8.8 on P6. Not explained; platform profile is `balanced`, CPU 65-68 C before the run. The noise-floor runs below are meant to size this.

New tools: `tools/suitesum.py` (one suite in numbers, text compared with a reference suite), `tools/noise.sh` (the queue below).

Housecleaning (done by a subagent, commits `c08620d`, `de27ba6`, `850a873`): six diagnostic outputs moved from the repo root to `diag/` with their references updated; README layout and tools tables brought in line with the tracked files; two stale lines in PLAN.md. ThinkPad, Mac clone and worktree in sync.
Left open by it: prompt-processing time at 4 GB is quoted as 28-31, 28-32 and 28-37 s in different places; the stored responses say 28.1-43.6 s (`all-4G-m0`) and 26.0-36.8 s (`all-4G-m0.5`). To be replaced by today's numbers.

Started 16:53: `tools/noise.sh nf` (detached). Suites in order, all 10 prompts each: ram-1, linux-1, pool-1 (these three are step 2), m05-1, ram-2, pool-2, m05-2, ram-t3, linux-2, m05-3, pool-t3, ram-3. Progress in `prof/suite/nf-queue.log`. Results to follow in the next entry.

## 2026-12-06 (evening): all 10 prompts on three profiles; server prompt cache cripples the pool; the SSD slows down when hot

Queue `tools/noise.sh nf`, focus box, prompt set 2, date pinned, 1,000-token cap. Stopped by hand after the third suite.

| suite | tok/s | prompt processing, mean | text against in RAM |
|---|---|---|---|
| `nf-ram-1` (12G) | 7.62 | 8.7 s | reference; 9 of 9 unchanged prompts identical to `k4-ram` of 26 Nov |
| `nf-linux-1` (4G) | 0.90 (0.74-1.13 per prompt) | 37.7 s (32.8-44.0) | identical on 10 of 10 |
| `nf-pool-1` (4G, pool 2800) | 0.77 | 28.4 s (22.1-36.6) | identical on 10 of 10 |

So the pool's "same text" holds on all 10 prompts, not only P6. Its speed does not: per prompt 1.59, 1.43, 0.90, 0.74, 0.60, 0.53, 0.62, 0.56, 0.55, 0.53 tok/s,
below plain Linux from P4 on. SSD read per token went from about 455 MB (P1) to 1,043 MB (P6) and 1,145 MB (P9).

Cause 1, found and fixed: llama-server keeps a copy of every finished prompt in its own memory (`--cache-ram`, default 8192 MiB), also with `cache_prompt: false` in the request.
- Server memory in RAM (`nf-ram-1/cg.tsv`): 225 MB at the start, 381 MB after 10 prompts.
- In `nf-pool-1`: anon 3,023 -> 3,156 MB, file cache 1,040 -> 907 MB. The weights every token needs (attention, output, router) take about 1 GB of file cache,
  so once the cache fell below that they were read from the SSD again on every token: Linux CPU per 5 minutes went from 15 s to about 200 s.
- Test in RAM, P1+P3+P5: default 225 -> 263 MB; with `--cache-ram 0` it stays at 236 MB. Text identical.
- `tools/suite.sh` now always passes `--cache-ram 0`. Check `nf-poolcheck` (4G, pool 2800, P1 P3 P5 P6): 1.58, 1.56, 1.63, 1.60 tok/s, anon flat at 3,034 MB, text identical.
- The Linux run has the same growth (anon 225 -> 381 MB) but 3.7 GB of cache to lose it from; its last two prompts were its slowest (0.79, 0.74).
- Meaning for the pool: 2,800 MB leaves no room at 4 GB for anything that grows. A longer context or a second slot would do the same as the prompt cache did.

Cause 2, found, not fixed: the SSD holding the model (nvme1, ESSENCORE) reads slower when hot.
- P6 in `nf-poolcheck` does the same work as on 25 Nov (`env-4G-pool2800`): 65.2% of picks in the pool against 65.4%, 420 MB pulled per token against 418. Speed 1.60 against 2.20 tok/s.
- Read speed inside the pool, from the `M` lines of the trace: 848 MB/s today, 1,293 MB/s on 25 Nov. 420 MB at those speeds is 495 ms against 325 ms; the measured gap per token is 167 ms.
- Direct sequential reads right after the run (`dd`, 4 MB blocks, 1.2 GB each, machine idle), with the SSD temperature:
  66 C 284 MB/s, 57 C 163, 57 C 226, 53 C 175, 55 C 424, 51 C 1,100, 49 C 757.
- The SSD sat at 52 C before any run today and reached 67 C from loading the model alone (11.6 GB). So every capped run today started on a hot SSD.
- Not known: the temperatures on 25 Nov (not logged), and whether the room, the lid or the two days of uptime make today different.
- The suite now logs it: `temp.tsv` per suite (`tools/tempwatch.py`: SSD C, CPU C, CPU MHz every 2 s) and `ssd_c=start-end` per prompt in `meta.txt`.

In RAM is also slower than on 26 Nov with identical text: 7.62 against 8.71 tok/s. CPU 78-88 C and 2.2-3.8 GHz during a one-prompt check. Not explained further.

Restarted 19:41 as `tools/noise.sh nf2` with `--cache-ram 0`, the temperature log, and a wait before each suite until the SSD is at 48 C or has stopped cooling.
Order: ram-1, linux-1, pool-1, m05-1, ram-2, pool-2, m05-2, linux-2, m05-3, ram-t3, pool-t3. Progress in `prof/suite/nf2-queue.txt`.
The three `nf-*` suites above keep their numbers as the "prompt cache on" record; they are not part of the noise floor.

## 2026-12-07: noise floor (queue `nf2`, 15 suites); capped speed drifts by up to 47% over the night; margin 0.5 does not repeat; 3 threads equal 4

Queue `tools/noise.sh nf2`, 6 Dec 19:41 to 7 Dec 03:04 (11 suites), then four more suites with the same `run` function from a scratch script
(`ram-3`, `linux-3`, then `pool-3`, `pool-t3b`) until 05:23. Focus box, prompt set 2, date pinned, 1,000-token cap, `--cache-ram 0`, AC power.
Before each suite the queue waited until the SSD was at about 50 C.

Conditions that changed during the queue:
- Platform profile: `balanced` until 6 Dec 21:02:43, then `performance` (switched on the laptop, at the start of P10 of `nf2-linux-1`). So `ram-1` and `linux-1` are on `balanced`, everything else on `performance`.
- Fan: automatic the whole night, 1,800-3,600 rpm (`prof/suite/nf2-fan.tsv`, every 10 s from 23:40: time, rpm, level, profile).

All suites in time order (`tools/suitesum.py` for speed and text, `tools/nfsum.py` for the SSD and temperature columns). MB/s is SSD megabytes read during generation divided by generation seconds; SSD, CPU and MHz are means over the prompts (`temp.tsv`).

| start | suite | tok/s | per prompt | prompt processing | SSD MB/token | MB/s | SSD C | CPU C | MHz | text against `nf2-ram-1` |
|---|---|---|---|---|---|---|---|---|---|---|
| 19:45 | `ram-1` | 7.43 | 7.00-7.64 | 7.8 s | 0 | | 58 | 84 | 3,038 | reference; identical to `nf-ram-1` |
| 19:58 | `linux-1` | 0.79 | 0.62-1.10 | 43.4 s | 564 | 448 | 68 | 83 | 2,997 | identical, 10 of 10 |
| 21:11 | `pool-1` | 1.16 | 0.92-1.54 | 30.8 s | 495 | 574 | 68 | 88 | 2,573 | identical, 10 of 10 |
| 22:03 | `m05-1` | 1.36 | 1.14-1.62 | 39.3 s | 292 | 397 | 68 | 92 | 2,996 | differs, 10 of 10 |
| 22:49 | `ram-2` | 7.14 | 5.44-8.22 | 8.3 s | 0 | | 57 | 87 | 2,985 | identical, 10 of 10 |
| 23:01 | `pool-2` | 1.32 | 1.15-1.61 | 29.7 s | 495 | 654 | 68 | 86 | 2,633 | identical, 10 of 10 |
| 23:47 | `m05-2` | 1.55 | 1.30-1.94 | 36.6 s | 276 | 429 | 68 | 94 | 3,252 | differs, 10 of 10; P2 cut off, no answer |
| 00:30 | `linux-2` | 0.81 | 0.68-0.99 | 37.4 s | 563 | 459 | 68 | 88 | 3,119 | identical, 10 of 10 |
| 01:40 | `m05-3` | 1.81 | 1.34-3.32 | 35.3 s | 237 | 430 | 68 | 84 | 3,294 | differs, 10 of 10; P4 cut off, no answer |
| 02:19 | `ram-t3` (3 threads) | 7.79 | 7.43-8.00 | 7.8 s | 0 | | 56 | 99 | 3,201 | identical, 10 of 10 |
| 02:28 | `pool-t3` (3 threads) | 1.60 | 1.49-2.04 | 26.3 s | 495 | 792 | 68 | 79 | 2,296 | identical, 10 of 10 |
| 03:05 | `ram-3` | 8.01 | 7.70-8.19 | 7.1 s | 0 | | 54 | 99 | 3,520 | identical, 10 of 10 |
| 03:13 | `linux-3` | 0.90 | 0.84-1.12 | 32.7 s | 566 | 511 | 68 | 79 | 3,339 | identical, 10 of 10 |
| 04:15 | `pool-3` | 1.71 | 1.57-2.06 | 24.0 s | 495 | 846 | 68 | 83 | 2,882 | identical, 10 of 10 |
| 04:49 | `pool-t3b` (3 threads) | 1.66 | 1.50-2.13 | 26.4 s | 496 | 821 | 68 | 80 | 2,324 | identical, 10 of 10 |

What it shows:

1. **Text.** Every lossless suite gives the same text as in RAM on all 10 prompts, on both profiles and on 3 or 4 threads. In RAM also matches the afternoon (`nf-ram-1`).
2. **The same configuration does not repeat in speed.** In RAM 7.14 to 8.01 (12%). 4 GB Linux 0.79 to 0.90 (14%). 4 GB pool on 4 threads 1.16, 1.32, 1.71 (47%).
   Every capped configuration got faster as the night went on; none got slower.
3. **The SSD reads 67-68 C during 100% of the prompts in every capped suite**, slow or fast, while its throughput rose (Linux 448 -> 459 -> 511 MB/s; pool on 4 threads 574 -> 654 -> 846 MB/s).
   Reading, not tested: the drive slows itself down to hold that temperature, so its speed is set by how fast heat leaves it, and a cooler room late at night lets it go faster.
   Room temperature was not logged. The wait before each suite only helps the first seconds: the model load alone brings the drive back to 67 C.
4. **Pool against plain Linux, pairs run back to back:** `linux-1` -> `pool-1` 1.47x; `pool-2` -> `linux-2` 1.63x; `linux-3` -> `pool-3` 1.90x. The pool wins in every pair by far more than the spread.
   Prompt processing: 24-31 s with the pool against 33-43 s on Linux.
5. **Cache-aware routing at margin 0.5 (on the Linux cache, no pool) does not repeat.** The three runs differ from in RAM and from each other on all 10 prompts
   (2,821, 2,959 and 3,335 tokens). Two of the 30 answers were lost to a reasoning loop that ran to the 1,000-token cap: P2 in `m05-2`, P4 in `m05-3`
   (P4 is the same "यात्रा पर हैं" loop that the baseline had before the prompt was reworded). The looping prompts run fast (1.94 and 3.32 tok/s) and inflate the suite figure.
   Without them: 1.36, 1.41, 1.51 tok/s. Against the pool run just before each: 1.17x (`pool-1` -> `m05-1`), 1.07x (`pool-2` -> `m05-2`). It halves SSD reads per token
   (237-292 MB against 564) but ends up about level with the lossless pool.
6. **3 threads against 4, back to back:** in RAM 7.79 against 8.01 (`ram-t3` -> `ram-3`); pool 1.66 against 1.71 (`pool-3` -> `pool-t3b`). 3% in both, inside the spread.
   The fourth thread adds nothing measurable. `pool-t3` at 02:28 looked 21-38% faster than `pool-1` and `pool-2`, but those ran 3.5 and 5 hours earlier; that was the drift of point 2.
7. **In RAM follows the CPU clock:** 7.43 at 3,038 MHz, 7.14 at 2,985 MHz (three slow prompts: P1 6.60, P9 5.45, P10 6.61), 8.01 at 3,520 MHz.
   On `performance` the CPU ran at 99 C in `ram-t3` and `ram-3`. Profile and time of night are mixed, so the profile's own effect is not known.

Rules that follow (README): a difference only counts between suites run back to back, and it has to be well above 15%. Speeds from different days or different hours are not comparable.

Not done: cooling the SSD (fan level needs sudo; asked 6 Dec), a room-temperature reading, the profile's own effect, scoring the margin-0.5 answers.
