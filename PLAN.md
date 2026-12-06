# Plan

## Motivation
Near-frontier open-weight models are free to download. Getting them to run at all on basic hardware, by
engineering around the limits, is the interesting part. The laptop is a fixed target to improve day after day.
Speed and a little output quality are things to trade and optimise; the hardware is not.

## Goal
Run DeepSeek V4 Flash (about 284B parameters, about 13B active per token, 82.5-162 GB as GGUF) on this ThinkPad
at a usable speed, and learn what it takes. "A couple of tokens per second" is the stretch target.

## The physics (estimates until measured)
- Each generated token reads every *active* weight once. Total model size matters less than active size.
- Three limits on this machine: 14 GB RAM, RAM read speed, SSD read speed.
- If everything a token needs is in RAM, speed is bounded by RAM read speed (a few tokens/sec for these models).
- If it is not, the token waits on the SSD, which is 10-20x slower.
- For a mixture-of-experts model larger than RAM, speed is decided by the cache hit rate: how often the experts
  a token needs are already in RAM. That depends on how skewed expert usage is (a few experts doing most of the
  work = high hit rate; even usage = low hit rate).

| Model | Params (total / active) | File | vs 14 GB RAM |
|---|---|---|---|
| gpt-oss-20b | 21B / 3.6B | 11.6 GB | fits |
| gpt-oss-120b | 117B / 5.1B | about 63 GB | 4.5x RAM |
| DeepSeek V4 Flash | 284B / 13B | 82.5 GB and up | 6x RAM and up |

## Roadmap

Original plan from 19 Nov, kept for the record. It has slipped: all work to 26 Nov was on 20b, moved there on 21 Nov because a 20b run takes minutes and 120b starts with a 63 GB file. The current order (expert loading on gpt-oss first, the maths on V4 Flash) is in [STATUS.md](STATUS.md).

| When | Model | Work |
|---|---|---|
| Days 1-2 | gpt-oss-20b | Baseline. Machine limits (RAM and SSD read speed). Profiling tools. RAM-capped runs (cgroup limit) to imitate a model that does not fit |
| Rest of week 1 | gpt-oss-120b | Naive run. What sits in RAM vs SSD. Expert usage and skew |
| Week 2 | gpt-oss-120b | One optimisation at a time, each measured against the baseline |
| Weeks 3-4 | DeepSeek V4 Flash | Apply what worked |

## Levers to try
System and runtime:
- Platform profile `performance`. Checked 20 Nov: it read `performance` after reboot and speed did not change
- Thread count (6 physical cores vs 12 threads)
- Native build vs prebuilt
- Radeon integrated GPU through Vulkan (stretches "CPU only"; decide before trying)

Bigger-than-RAM, mixture-of-experts specific:
- Expert profiling: which experts fire, how skewed, per kind of prompt
- Pinning: lock always-used weights and the hottest experts in RAM
- Read path: large explicit reads instead of page-fault loading from a memory-mapped file
- File layout: reorder the GGUF so experts used together sit together
- Prefetch: predict the next layers experts and start reading early
- Harder quantisation for rarely-used experts

Reading: see [docs/reading.md](docs/reading.md).

## Still to decide or build
- A small fixed, graded question set, so results read "X tokens/sec at Y quality"
- Whether mainline llama.cpp loads DeepSeek V4 Flash or a fork is needed (sources disagree). Hint, 21 Nov: this llama.cpp version has a code comment referencing V4 Flash in the expert-routing code; loading the model has not been tried
- Storage: mount the 149.5 GB "Second drive" partition for models (needs sudo); reformat to ext4 later if its contents can go. Mounting was not part of what Sakthi approved. Sakthi offered to remove the partition; advice was not to merge, because it sits before the Ubuntu partition
- Where the git remote lives

## Writing
Weekly posts on Twitter, milestones on LinkedIn, articles if something clicks. Lead with measured numbers and
method. Negative results count. Suggested first post (19 Nov): get V4 Flash loading at all and record the naive number. Reproducing a known result on this hardware also counts. Nothing drafted yet.

## Come back to: break the model on purpose
Flip bits in the weights deliberately and measure how the output changes. The faulty RAM did this by accident
(see LOG.md, 2026-11-20) and the model still answered correctly.

Kept for this:
- `models/gpt-oss-20b-Q4_K_M.corrupt.gguf`: the first download, with permanent bit flips on disk
  (direct-read sha256 `55df2caf...`). The clean file is sha256 `c2753664...`.
- Fault signature: bit 326 of a 64-byte line (byte 0x28, bit 6, value 0x40), flipping both ways. Physical
  clusters at `0x3ed250000`, `0x3ed8d8000`, `0x3edec0000`, `0x3ef74c000`, `0x3effcc000` (16 KB each).

To do:
- Diff clean vs corrupt for the exact flipped bits, and map each file offset to its tensor (layer, expert).
- Same prompts and seed on both files: do outputs differ?
- Controlled flips in a copy: high vs low bit; expert vs attention vs router vs embedding weights.
- Dose-response: 1, 10, 100, 1000 random flips. Where does quality degrade, where does it collapse?
- Does a flip in a rarely-used expert matter less than one in a hot expert?

## 20b worklist

Everything here runs on gpt-oss-20b. In order; each step feeds the next.

| # | Implement | Learn |
| - | --------- | ----- |
| 1 | Measure RAM read speed and SSD read speed (sequential, and random at 4 KB / 1 MB) | The two ceilings of this machine. Does "RAM speed / active bytes per token" predict the measured 11 tokens/sec? |
| 2 | Thread sweep (1 to 12), then native build vs prebuilt, all through `bench.py` | Cores vs hyperthreads. Whether generation is limited by the CPU or by RAM speed. Why the power profile changed nothing |
| 3 | `tools/ggufmap.py`: list every tensor with size and kind (embeddings, attention, router, experts) | What is actually in the 11.6 GB. How much every token needs vs how much is experts. What `Q4_K_M` means and why all quants are the same size |
| 4 | Residency map: which parts of the file are in RAM, per tensor, at load, after one prompt, after many | Memory-mapping and the page cache. Cold vs warm start. What "loading a model" really is |
| 5 | Profile one generation run (`perf`): where the time goes | Which code is hot. Why prompt processing is 37 tokens/sec and generation is 11 |
| 6 | Patch llama.cpp to log which experts the router picks, per layer, per token | The key number: how skewed expert usage is, and whether it changes with the kind of prompt |
| 7 | Graded question set (20-30 questions) with a scoring script | How to tell if a change hurt quality. How repeatable outputs are at fixed seed |
| 8 | RAM-capped runs: limit the server to 8, 6, 4 GB and benchmark each | What bigger-than-RAM looks like: speed vs RAM curve, where it falls off a cliff, how much the SSD is read per token |
| 9 | Under the cap, one trick at a time: pin the hot experts, reorder the file by usage, prefetch | Which levers move the number, and by how much. This is the rehearsal for 120b |
| 10 | Side quest: clean vs corrupt file, then deliberate bit flips | How fragile the weights are (see "Come back to") |

Notes
- Steps 1-5 are understanding, 6-8 are the tools the whole project depends on, 9 is the first real optimisation.
- Why do step 9 on 20b at all: a run takes minutes on an 11.6 GB file. On 120b every experiment starts with 63 GB.
- What will not carry over: 20b has 32 experts per layer, 120b has 128. The skew and the hit rates will differ, so 20b gives the method and the tools, not the numbers.
- Needs sudo: installing `perf` (step 5). Dropping the RAM cache between capped runs (step 8) turned out not to need it: `tools/suite.sh` drops the model file from the cache itself.

Focus box for 20b (Sakthi, 26 Nov 2026): 2 cores / 4 threads + 4 GB RAM. Every 20b experiment and comparison is run and judged in this box (`tools/suite.sh` defaults, cap `4G`). In-RAM runs are the reference only. Numbers from the earlier 6-thread unpinned runs are not comparable.

Status on 26 Nov 2026

| # | Status | What exists |
| - | ------ | ----------- |
| 1 | Partly | SSD: about 1.3 GB/s with direct 4.2 MB reads. RAM speed and small random reads not measured |
| 2 | Not run | Only 6 threads, and 2 vs 4 threads on 2 cores (8.47 vs 9.29 tok/s in RAM) |
| 3 | Done | 87% of the file is expert weights |
| 4 | Done | At load and per token (`tools/experts.py`, `tools/ramwatch.py`) |
| 5 | Not run | `perf` needs sudo. Own per-step timing covers part of it |
| 6 | Done | Pick trace per layer and token |
| 7 | Partly | 10 prompts (`prompts/set1.txt`). Answers compared by eye, no scoring script |
| 8 | Done | 8 GB 7.3 tok/s, 6 GB 3.4, 4 GB 1.3-1.4 (6 threads) |
| 9 | Partly | Pinning on paper only (`tools/replay.py`). Reorder and prefetch not run. Run instead: cache-aware routing, expert pool |
| 10 | Not run | No flip tests |

Backlog and ideas, status on 26 Nov 2026

| Item | Status | Result so far |
| ---- | ------ | ------------- |
| Cache-aware routing | Run, 10 prompts, 6 threads | 2.16 against 1.31 tok/s; answers change |
| Expert pool (own cache, larger pages) | Run, P6 only | 2.20 against 1.09 tok/s in the focus box, same text |
| Parallel reads of picked experts | Run inside the pool | 2.13 against 2.09 with one reader |
| SSD ceiling | Measured | About 1.3 GB/s |
| CPU limit as a benchmark setting | Done | Default is 2 cores / 4 threads |
| Cache drop rules | On paper | Replay only; pool uses least recently used |
| Run-ahead with a stand-in expert | On paper | 94.8% of later picks stay the same |
| Read-ahead for the next token | Not run | 42% of picks repeat the previous token's |
| More tokens per load | Not run | Pick logs: 2 tokens together need 151 experts, not 192 |
| Prompt processing at 4 GB | No dedicated run. Sakthi, 25 Nov: "will optimise that next" | Pool: 30 s to about 15 s as a side effect. Hypothesis: each prompt batch touches nearly every expert. First tests: one batch instead of three, save the processed prefix, keep the server running |
| Linux page-handling time | Not profiled (sudo) | Pool: 1,000 to 24 ms per token |
| In-RAM experts first within a layer | Closed | Reordering alone gains nothing (LOG.md, 25 Nov) |
| More than 4 experts per token | Run 26 Nov, in RAM, "always 6 or 8" only | Answers hold, no gain, 24% / 39% slower. Sakthi's narrower idea (extras only when already in RAM) and the cost at 4 GB are untested; needs a harder prompt set |
| Routing that prefers experts in the pool | Not built | Owed: the speed-against-quality curve Sakthi asked for on 22 Nov. A margin sweep (0, 0.1, 0.25, 0.5, 1.0) was started 25 Nov and stopped at a tenth; only 0.1 and 0.5 have run |
| CPU's direct access to RAM and SSD | Not run | |
| Usage profile for the benchmark | Not done | |
| MoE vs looped transformers | Not run | |
| Fewer experts per token (V4 Flash: 6 to 4) | Not run | The one lever that cuts both the maths and the bytes read; changes output (review, 26 Nov) |
| Speculative decoding | Not run | Unchecked: whether a small model with the same tokeniser exists for gpt-oss, and whether it pays off here |
| Spare CPU buying quality | Parked | Alternatives offered 25 Nov: more reasoning tokens, or generate twice and compare. Stored tokens cannot be re-run cheaply: every later layer would have to be redone |
| llama.cpp built-in baselines | Not run | `--load-mode dio`, `--lazy-mode` (docs/reading.md) |
| `--no-repack` as the `start.sh` default | Not done | Recommended 22 Nov; the `bench.csv` baseline was recorded with repack on a swapping machine |
| Find the faulty RAM stick | Not done | Offered 20 Nov: memtest with one stick removed at a time |
| Many-users sizing (school, 100 students) | Paper exercise only | With many users nearly every expert is in use each step, so the MoE advantage goes; it becomes a GPU sizing problem. Possible article |

Open observations, never followed up: model CPU time rises under the cap and with the pool (510 to 774 to about 1,600 ms per token; spinning threads is a guess). The 12 GB pool control ran slower than the 4 GB run. No zero-logging run on the current build (an earlier build did 12.3 against 10.9 tok/s). Whether the watcher process slows the server. P5 baseline answer ends "Neptun".

Next: see the ordered list in [STATUS.md](STATUS.md).

## Idea: cache-aware routing (from 22 Nov 2026)

Sakthi's wording, 22 Nov: "maybe add some weightage for already loaded expert was cold expert. What if I pick 5th one instead of 4th". So the bonus form was the original idea; the hard swap is what got built first.

When the router picks its top 4 experts, nudge it toward experts that are already in RAM. Example: if the 4th-ranked expert is on the SSD only and the 5th-ranked is in RAM, take the 5th.

- Only matters when the model does not fit in RAM (RAM-capped 20b, then 120b). On uncapped 20b every expert is already in RAM.
- It changes the model's output, so it needs the quality question set to judge it. This is a speed vs quality trade, not a free win.
- First thing to measure (comes free with the router logging in worklist step 6): how close are the 4th and 5th scores usually? If they are often nearly tied, swapping should cost little.
- Knob to sweep: only swap when the 5th score is within some margin of the 4th. Margin 0 = unchanged model.
- Simplest implementation: add a bonus to the router scores of in-RAM experts before the top-4 pick, but blend with the original scores.
- Needs: knowing which experts are in RAM (track it ourselves, or ask the kernel with `mincore`).
- Prior work to read first: "Mixture of Cache-Conditional Experts for Efficient Mobile Device Inference" (Skliar et al., arXiv 2412.00099): training-free, favours experts already in RAM, reports up to 2x on phones. Follow-ups: CECAR (NeurIPS 2026; says a plain in-RAM yes/no bonus can make routing unstable) and arXiv 2512.12990 (caches experts at reduced precision).

## Backlog (from 25 Nov 2026)

Decided with Sakthi on 25 Nov 2026. Bench track stays single user on one device.

Next (P1)
- Done, see the measurement below. Parallel reads of picked experts: when the router picks 4 experts, request all of them in a few large reads. First measure what the SSD can deliver when asked properly (today about 670 MB/s through page faults).
  Measured 25 Nov inside the expert pool: about 1.3 GB/s with direct reads, one reader or six (the 620-910 MB/s from tools/ssdceil.py was an under-measurement). Linux page faults managed about 670 MB/s.
- Read-ahead for the next token on the cores that are free while a read is in flight (42% of picks repeat the previous token's pick).
- Prompt processing at 4 GB (28-31 s against 3 s in RAM).

Backlog
- CPU thread limit as a benchmark setting, like the RAM cap. Runs so far use 6 threads on a 6-core / 12-thread CPU with nothing held back. Needs `-t N` plus pinning to N cores (cpuset is not delegated to this user, so `taskset`). Settled 25 Nov as 2 cores / 4 threads; which real device that stands for was asked and not answered.
- Linux page-handling time: 1,237 ms of CPU per token at 4 GB, more than the model's own maths. Find what it is spent on (profiler needs sudo) and cut it (larger reads, larger pages).
- How to benefit from the CPU's direct access to RAM and SSD (the model file is mapped straight from disk; a GPU needs it copied into its own memory first).
- Usage profile for the benchmark (2000 ft view, not a setup to build now): typical prompt size, session length, and whether idle time between one user's turns can be used, including by other users. Decides what the benchmark prompts and sessions should look like.

Exploration (P2)
- MoE vs looped transformers: possibly mimic or build a small looped model ourselves to see what it yields.

Added later on 25 Nov 2026 (from Sakthi's comments)
- Larger pages / fewer, larger loads. Today the file cache holds this model in 4 KB pages (FileHugePages 0) and the SSD read-ahead setting is 128 KB. Options: larger requests from inside the server (no sudo), or the server keeping its own expert cache in 2 MB pages, read with direct I/O, with its own eviction rule (ties to the cache policy replay).
- More work per load ("tokens per load"): use each loaded expert for several tokens instead of one. Candidates: speculative decoding (a small draft model proposes k tokens, the big model checks them in one batch), several streams at once. Evidence so far: 2 tokens together need 151 experts, not 192; 4 need 215, not 384. Prompt batches at 4 GB run at about 3 tokens/sec against 1.3 for generation.
- Read-ahead guess quality: test on paper with the pick logs before building (Sakthi: one path, accepted).
- SSD holding the model: ESSENCORE NVME GEN3, 238.5G (nvme1n1). Ceiling not measured yet.

## Open point: what the CPU does during a miss (from 25 Nov 2026)

Sakthi: when a needed expert is not in RAM and is being pulled from the SSD, what useful work can the CPU do meanwhile? It need not cut the stall itself. Ideas thrown together, none tested:
- Run the token on an expert that is already in RAM, knowing it is a stand-in (Sakthi).
- Run a guessed next token on the same weights (Sakthi).
- Run the previous token again on these experts (Sakthi; Claude: no gain, its result is already stored).
- Speculative decoding (Sakthi).
- Claude: "run ahead": carry on down the layers with the stand-in expert only to find out which experts the later layers will want, request those early, then redo the maths with the real expert when it arrives. Output unchanged. Model maths is only 12-18% of thread time at 4 GB, so doing it twice is affordable.
- Claude: within one layer, do the experts that are in RAM first while the missing one loads.
First check, on paper: if one expert is replaced by a stand-in, how many of the later layers still pick the same experts? That is the hit rate of run-ahead.

Decision (Sakthi, 25 Nov 2026): build our own layer that decides which experts to keep in RAM and which to pull, then experiment
on top of it (eviction rule, parallel pulls, in-RAM experts first, run-ahead, read-ahead). Run-ahead evidence: 94.8% pick agreement (LOG.md, 25 Nov).
Open (Sakthi): can idle CPU buy better reasoning, e.g. by re-running earlier tokens on the next set of experts? Not clear how; parked.

Idea (Sakthi, 25 Nov 2026): experts already in RAM at layer n are sitting idle for token k if the router did not pick them. Multiply anyway and get something out of it.
Claude: a result only counts if a later step uses it. Three possible users: the answer itself (use more than 4 experts per token when the extra ones are in RAM), a stand-in for a missing expert (cache-aware routing, tested), a prediction of later picks (run-ahead, 94.8%).
The new one is the first. Cheap test, in RAM: 6 or 8 experts per token instead of 4, compare answers on the 10 prompts. Claude expects neutral or slightly worse, since the model was trained with 4; untested.

Expert pool v1 built 25 Nov 2026 (`patches/apply_pool.py`, `POOL=<MB>`): own slots, direct reads, LRU. P6 at 4 GB: 2.35 tok/s against 1.28, same text. Next on top of it: all 10 prompts, better drop rules, routing that prefers experts in the pool, read-ahead.

Benchmark setup decided 25 Nov 2026 (Sakthi): 2 cores / 4 threads + 4 GB RAM. Default in `tools/suite.sh` (`CPUS=0-3 THREADS=4`, taskset). This settles the backlog item "CPU thread limit as a benchmark setting". P6 baseline in this setup: in RAM 9.29 tok/s, 4 GB Linux 1.09, 4 GB expert pool 2.20.
Result (26 Nov 2026): 6 or 8 experts per token in RAM keeps the answers correct on the 10 prompts, shows no gain, costs 24% / 39% of speed (LOG.md). Next if pursued: a harder prompt set, and the narrower version (extras only when already in RAM) inside the expert pool.
