# thinkpad-inference

Running large open-weight LLMs on a ThinkPad (CPU only), measuring it, and making it faster one change at a time.

- Where things stand and what is next (read this first): [STATUS.md](STATUS.md)
- Every idea, who proposed it, what was tested: [PLAN.md](PLAN.md)
- Dated measurements: [LOG.md](LOG.md)
- How one token runs through the model, glossary: [docs/how-it-works.md](docs/how-it-works.md)
- Sakthi's questions and ideas with answers: [docs/questions.md](docs/questions.md)
- Things to read: [docs/reading.md](docs/reading.md)
- Independent review and feasibility maths (26 Nov 2026, frozen): [docs/review-2026-11-26.md](docs/review-2026-11-26.md)

## Machine

| | |
|---|---|
| Host | `<thinkpad-host>` (Tailscale `<thinkpad-ip>`), Ubuntu 26.04. Repo at `~/gpt-oss`. Tailscale SSH may ask for a browser approval at `login.tailscale.com`. VS Code: `code --remote ssh-remote+<thinkpad-host> ~/gpt-oss` |
| CPU | Ryzen 5 4600U, 6 cores / 12 threads, AVX2 |
| RAM | 2 x 8 GB DDR4 at 2400 MT/s, 13.7 GB usable, 4 GB swap. 640 MB at `0x3d0000000` is excluded at boot because of a hardware fault (LOG.md, 2026-11-20 and 2026-11-22) |
| Disks | two 238.5 GB NVMe SSDs. `nvme1n1`: Ubuntu root 87.9 GB + unmounted NTFS "Second drive" 149.5 GB. `nvme0n1`: Windows |

## Layout (`~/gpt-oss` on the ThinkPad)

| Path | What | In git |
|---|---|---|
| `STATUS.md`, `PLAN.md`, `LOG.md`, `docs/` | The pages linked at the top | yes |
| `start.sh`, `stop.sh` | start/stop `llama-server` on the Tailscale address, port 8080 | yes |
| `bench.py` | three fixed prompts, appends tokens/sec to `bench.csv` | yes |
| `bench.csv` | every benchmark row ever recorded | yes |
| `build.sh` | builds llama.cpp from source with native CPU flags | yes |
| `llama-b12554/` | prebuilt llama.cpp (CPU), the baseline binary | no |
| `src/`, `build/` | llama.cpp source at tag `b12554` and the native build | no |
| `models/` | GGUF files: the clean 20b file, and the corrupt first download kept for the bit-flip test (PLAN.md, "Come back to") | no |
| `tools/` | Experiment and analysis tools (table below). Started by the suite itself: `cgwatch.py`, `ramwatch.py`. Charts: `expertchart.py`, `viewpng.py`. From before the suite (22 Nov): `memcap.sh`, `profile.py`, `memrun.sh`, `timeline.sh`, `loadcheck.sh`, `smaps.py`. Also `compare.py` (suites side by side), `fetch-direct.sh` (verified download), `diffgguf.py`. RAM fault diagnostics: `cachecheck.py`, `badpages.py`, `ramcover.py`, `memcheck.c`, `devmemtest.py`, `devmemfill.py`, `diag-root.sh`. Boot exclusion of the faulty range: `apply-memmap.py`, `set-memmap.py`, `grub-dryrun.sh` | yes, except the compiled `tools/memcheck` |
| `patches/` | The llama.cpp edits, kept as scripts because `src/` is not in git. `node-trace.patch` is the resulting diff; each script rewrites it | yes |
| `prompts/set2.txt` | The 10 test prompts, P1 to P10 (labels in `set1.labels`). `set1.txt` is the set used up to 26 Nov; set 2 differs only in P4, which adds "Give only the translation." because the old P4 never answered | yes |
| `prompts/template-20b-2026-11-26.jinja` | The model's own prompt template with "Current date" fixed to 2026-11-26. The suite passes it to the server, so the text of a run does not depend on the day it was made | yes |
| `prof/suite/` | One folder per run | per-prompt results and summaries yes; `trace.tsv`, `ram.bin` and logs no |
| `prof/p1-*/` | Single-prompt runs on P1 from 22-23 Nov, before the suite existed | yes, except `trace.tsv` |
| `diag/` | Outputs of the RAM fault diagnostics, 20-22 Nov (LOG.md, 2026-11-20 and 2026-11-22) | yes |
| `server.log`, `server.conf` | Log and settings of the last server start (`start.sh`; the suite also writes `server.log`) | no |

## Rebuild from scratch

```bash
mkdir -p models src   # build.sh unpacks the source into src/
# prebuilt llama.cpp
curl -sL https://github.com/ggml-org/llama.cpp/releases/download/b12554/llama-b12554-bin-ubuntu-x64.tar.gz | tar xz
# model, 11.6 GB, written with direct I/O and checksum-verified
tools/fetch-direct.sh https://huggingface.co/unsloth/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-Q4_K_M.gguf models/gpt-oss-20b-Q4_K_M.gguf c27536640e410032865dc68781d80a08b98f8db5e93575919af8ccc0568aeb4f
./build.sh        # optional native build (needs gcc, uv)
```

## Patched build

The source build carries three patches, applied in this order from the repo root, then rebuilt:

```bash
patches/apply_trace.py && patches/apply_residency.py && patches/apply_pool.py
./build.sh
```

| Patch | Adds | Switched on by |
|---|---|---|
| `apply_trace.py` | Per-step timing in the CPU compute loop | `GGML_NODE_TRACE=<file>` |
| `apply_residency.py` | Router picks and scores, the routing policy, exact check of what is in RAM | `GGML_ROUTE_MARGIN=<m>`, `GGML_TRACE_RES=1` |
| `apply_pool.py` | The expert pool: own RAM slots, direct reads, LRU | `GGML_EXPERT_POOL_MB=<n>` |

## Run an experiment

Everything on 20b is run and judged in the focus box: 2 cores / 4 threads + 4 GB RAM. Those are the defaults of `tools/suite.sh`.

```bash
tools/suite.sh <name> <cap> [max_tokens=1000] [first N prompts]
tools/suite.sh ram-ref 12G                 # in-RAM reference (12G, not "none": see rules)
tools/suite.sh linux-4G 4G                 # Linux page cache under the cap
POOL=2800 tools/suite.sh pool-4G 4G        # expert pool of 2,800 MB
ONLY="6" POOL=2800 tools/suite.sh quick 4G # one prompt, for a quick check
GGML_ROUTE_MARGIN=0.5 tools/suite.sh routed 4G   # cache-aware routing; changes the output
```

Other settings: `TEMPLATE=model` (the template inside the model file, with today's date), `PROMPTS=prompts/set1.txt` (the old prompt set), `EXACT=1` (exact in-RAM state per step, slower), `CPUS=all THREADS=6` (the old unpinned setup), `EXTRA="<server flags>"`.

Output lands in `prof/suite/<name>/` (`trace.tsv`, `cg.tsv`, `ram.bin`, one `pNN/` per prompt). Then:

| Tool | Use |
|---|---|
| `tools/experts.py <run dir>` | Which experts each token used and whether each was in RAM. The suite runs it on each `pNN` when it finishes (output in `pNN/experts.txt`) |
| `tools/suitesum.py <suite> [<suite> ...]` | Per prompt: tokens, tokens/sec, prompt seconds, finish reason, and whether the text is identical to the first suite. Totals per suite |
| `tools/noise.sh <tag>` | Queue of repeated suites for the noise floor (in RAM, 4 GB Linux, 4 GB pool, routing margin 0.5, 3 threads). Run detached; progress in `prof/suite/<tag>-queue.txt`; restarts where it stopped; lets the SSD cool before each suite. Do not edit it or `suite.sh` while it runs |
| `tools/tempwatch.py <disk> <out.tsv>` | SSD and CPU temperature and CPU frequency every 2 s. The suite starts it (`temp.tsv`) |
| `tools/nfsum.py <suite> [<suite> ...]` | One line per suite: tokens/sec, per-prompt range, prompt seconds, SSD MB per token and MB/s during generation, mean SSD and CPU temperature and CPU MHz over the prompts |
| `tools/summary.py <baseline pNN> <pNN> ...` | One table of the main numbers, runs as columns |
| `tools/matrix.py <baseline suite> <suite> ...` | Whole suites compared prompt by prompt, with answers |
| `tools/where.py <pNN>` | Where the time went per generated token |
| `tools/agree.py <exact suite> <routed suite>` | How well a stand-in run predicts the exact run's picks |
| `tools/replay.py <run dir> [slots]` | Replay a pick trace through cache policies |
| `tools/sweep.sh <cap> "<margins>"` | Routing-margin sweep |
| `tools/ggufmap.py <file.gguf>` | What is in the model file, by kind |
| `tools/ssdceil.py <file.gguf>` | SSD speed test. It under-measures; the pool's own trace gives the real 1.3 GB/s |

`start.sh`, `stop.sh` and `bench.py` are the 20 Nov setup (prebuilt binary, 6 threads, three prompts). They are kept for serving the model, not for experiments. `start.sh` does not pass `--no-repack`; the recorded `bench.csv` baseline was taken that way on a swapping machine.

```bash
./start.sh        # defaults: BIN=prebuilt THREADS=6 CTX=4096
./stop.sh
tail -f server.log
```

From another machine on the tailnet:

```bash
curl http://<thinkpad-ip>:8080/v1/chat/completions -H "Content-Type: application/json" -d "{\"model\":\"gpt-oss-20b\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}]}"
```

## Rules for experiments

1. Change one thing, run it in the focus box, write the result and what was learned in `LOG.md`.
2. A speed number only counts alongside a check of the output against the baseline.
3. The hardware is fixed. No upgrades.
4. Runs made up to 26 Nov can only be compared within one day: the date sat in the prompt template and changed the text. Since 6 Dec the suite fixes the date to 2026-11-26 (checked: P1, P3, P5 and P6 reproduce the 26 Nov text exactly), so runs from different days are comparable as long as they use the same template and prompt set (both are recorded in `meta.txt`).
5. Collect picks in RAM, not under the cap. Picks do not depend on the cap, and an in-RAM run takes a minute against eight.
6. Use a 12 GB cap for in-RAM runs, not "none". The 25 Nov outage hit seconds into an uncapped run.
7. One fresh server per run; the suite restarts it and drops the model from the file cache first. It also starts the server with `--cache-ram 0`: by default llama-server keeps every finished prompt in its own memory, which at 4 GB pushes model weights out as a suite goes on (6 Dec).
8. Long suites run detached. They survive an SSH drop, not a laptop outage.
9. Name runs by what they test and by prompt number (P1 to P10), not by prompt text.
10. Write each number with how it was got: measured, calculated or scaled, and at what thread count.
11. Ask before any sudo, boot or disk change. The Windows drive is left untouched.
12. A speed under the cap only counts with the SSD temperature next to it (`ssd_c=` in `meta.txt`, `temp.tsv`). The SSD reads several times slower when hot.
13. Compare speeds only between suites run back to back, and only believe a difference well above 15%. The same configuration moved 12-14% between runs and up to 47% over one night (7 Dec). Keep the platform profile and fan setting fixed for a whole queue and write them down.

## How we work

Sakthi's stated preferences, with dates:

- "please dont take things at face value, if I have assumed things incorrectly, do let me know" (19 Nov). Push back.
- Plans as two columns: "what to implement and what to learn" (21 Nov).
- Quick turnaround before long runs: "run 1-2 diff configs on 1 prompt and get back" (25 Nov).
- The numbers wanted in one view: tokens/sec, CPU idle time, time moving data between RAM and SSD, total time, output token count, experts taken from RAM, experts taken from SSD (25 Nov).
- Images for charts and diagrams; embedded interactive pages did not display (22 Nov).
- Explanations with pictures and named steps, and Sakthi's own mental model checked against them.
- Podman was considered and skipped (22 Nov); a container file is worth doing only when publishing.
- The laptop is the one target. Renting a machine is for a specific job only (19 Nov).
- The ThinkPad copy is the one edited; the Mac clone pulls from it.
