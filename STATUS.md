# Status

Last updated: 27 Nov 2026. Read this first; it is the one page that says where the project stands and what comes next.
Detail lives in [PLAN.md](PLAN.md) (ideas, worklist, backlog), [LOG.md](LOG.md) (dated measurements) and
[docs/review-2026-11-26.md](docs/review-2026-11-26.md) (independent review and feasibility maths).

## Where things stand

- **Goal:** DeepSeek V4 Flash on this exact ThinkPad at a usable speed. No hardware upgrades.
- **Model in use:** gpt-oss-20b only. gpt-oss-120b and V4 Flash have not been downloaded or run.
- **Roadmap:** behind the original plan, which had 120b starting in week 1. All eight days so far went into 20b under a RAM cap, which stands in for a model that does not fit.
- **Focus box for 20b:** 2 cores / 4 threads + 4 GB RAM (`tools/suite.sh` defaults). In-RAM runs are the reference only.
- **Agreed order of work (Sakthi, 26 Nov):** make expert loading very good first; look at the compute cost when V4 Flash is reached.

## The two directions

Time per token splits into two terms (variables in "The model" below): `T = Tc + (1 - h) * E / R`.

| | Direction 1: expert loading | Direction 2: the maths |
|---|---|---|
| Term it shrinks | `(1 - h) * E / R`, the wait for experts not in RAM | `Tc`, the compute time |
| Levers | Raise hit rate `h` (eviction, pool-aware routing), raise read speed `R` (direct reads, file layout), hide reads behind compute (read-ahead, run-ahead) | Faster kernels, prefetch, huge pages, thread count, fewer bytes touched per token |
| Worked on with | gpt-oss-20b under the 4 GB cap, now | DeepSeek V4 Flash, once reached |
| Why that order | On capped 20b the wait is about 82% of a token and compute 18% | On V4 Flash compute is 42-64% of a 2 tok/s budget, so it caps speed at 3-4.7 tok/s whatever the cache does |
| Next steps below | 1 to 8 | 9, plus the llm.asm notes in the reading list |

## Numbers that matter

Focus box, prompt P6 only, output identical in every run (LOG.md, 25 Nov):

| Run | Tokens/sec | SSD read per token | Linux CPU per token |
|---|---|---|---|
| In RAM | 9.29 | 0 MB | 2 ms |
| 4 GB, Linux page cache | 1.09 | 506 MB | 1,000 ms |
| 4 GB, own expert pool (2,800 MB) | 2.20 | 420 MB | 24 ms |

Older setup (6 threads, unpinned, all 10 prompts), not comparable with the table above:

| Run | Tokens/sec | Output |
|---|---|---|
| In RAM | 11.18 | reference |
| 4 GB, Linux page cache | 1.31 | identical |
| 4 GB, cache-aware routing, margin 0.5 | 2.16 | differs on all 10 prompts |

Machine constants: SSD about 1.3 GB/s with direct 4.2 MB reads; RAM delivers about 26 GB/s during generation (calculated, not measured).

## What is established

- 87% of the 20b file is expert weights, and under a cap 91% of generation time is the expert step waiting on the SSD.
- The expert pool (own slots, direct reads, LRU) doubles speed at 4 GB with unchanged output. The gain came from removing Linux page handling, not from smarter eviction.
- Fewer cores cost little: 6 cores to 2 cores took in-RAM speed from about 11 to 9.3 tokens/sec.
- Parallel reads add almost nothing (2.13 against 2.09 tokens/sec).
- Using 6 or 8 experts per token keeps answers correct, shows no gain, and costs 24% / 39% of in-RAM speed.
- A run on stand-in experts predicts 94.8% of the exact run's picks. That figure is an upper bound (see the review).

## What is not established

- **The pool's "same text" claim** rests on one prompt (P6).
- **Quality of cache-aware routing.** Eight answers were read by hand and one had a factual reversal. There is no scoring script.
- **Noise.** Every configuration has run once; in-RAM speed varies 10-15% between prompts.
- **Whether the 4 GB cap flatters the pool.** A cgroup cap makes the faulting thread do its own reclaim, which may make the Linux baseline look worse than a truly full machine would.
- **Whether 20b's expert reuse carries over to bigger models.** The 20b data puts the V4 Flash hit rate anywhere from 17% to 89%.
- **The cause of the RAM corruption.** memtest86+ passed. 640 MB is excluded at boot as a workaround.
- **SSD dropouts.** The NVMe power-state kernel parameter suggested by the kernel was never applied (needs sudo).

## The model: what to hit and what to expect

From the review ([docs/review-2026-11-26.md](docs/review-2026-11-26.md), "Feasibility model"). Checked once: on the 20b pool run it predicts 0.413 s per token against 0.426 s measured.

Per model:

| Variable | Meaning |
|---|---|
| `L` | Layers |
| `N` | Experts per layer |
| `k` | Experts used per layer per token |
| `s` | Bytes per expert |
| `D` | Dense (non-expert) bytes kept in RAM |
| `W` | Working memory |

Per machine: `M` RAM, `R` SSD read speed (1.3 GB/s), `B` memory bandwidth (about 26 GB/s, calculated).

| Quantity | Formula |
|---|---|
| Expert bytes per token | `E = L * k * s` |
| Cache slots | `C = (M - D - W) / s` |
| Cache as a share of all experts | `f = C / (L * N)` |
| Cache depth in tokens | `d = C / (L * k)` |
| Compute time per token | `Tc = (E + dense bytes touched) / B` |
| Time per token at hit rate `h` | `T = Tc + (1 - h) * E / R` |
| Hit rate needed for a target speed | `h* = 1 - (1/target - Tc) * R / E` |

| | 20b at 4 GB | 120b | V4 Flash (82.5 GB quant) |
|---|---|---|---|
| `L` x `N`, `k` | 24 x 32, 4 | 36 x 128, 4 | 43 x 256, 6 |
| `s` | 13.2 MB | 13.2 MB | ~6.9 MB |
| `E` | 1.27 GB | 1.90 GB | 1.78 GB |
| `C` | 216 | ~757 | ~1,090 |
| `f` | 28% | 16% | 10% |
| `d` | 2.25 tokens | 5.3 tokens | 4.2 tokens |
| `Tc` | 0.09 s | 0.12 s | 0.21-0.32 s |

What to hit: `h*` in the table below. What to expect: the replay of 20b traces gives LRU 66% / 46% / 17% at `f` = 28% / 16% / 10%, and 94% / 89% when matched by depth `d` instead. The real answer needs a trace from the real model (next step 8).

## End-goal arithmetic

V4 Flash figures are derived from configs, not measured.

| | gpt-oss-120b | DeepSeek V4 Flash (82.5 GB quant) |
|---|---|---|
| Speed if fully in RAM | ~8 tok/s | ~3 to 4.7 tok/s |
| Speed with zero cache hits | 0.63 tok/s | 0.59 tok/s |
| Hit rate needed for 1 tok/s | 40% | 50% |
| Hit rate needed for 2 tok/s | 74% | 87% |
| Share of experts that fit in RAM | ~16% | ~10% |
| 2 tok/s | borderline | implausible without lossy changes |

A realistic V4 Flash target on this laptop is nearer 1 token/sec than 2.

## Next steps, in order

1. **Fix the prompt set.** Pin the date in the template and raise the token cap until every prompt answers. P2 and P4 produce no answer today; P4 fails even at 1,000 tokens.
2. **Run all 10 prompts in the focus box** on three profiles (in RAM, 4 GB Linux, 4 GB pool). About an hour. Confirms or breaks "same text" for the pool.
3. **Get the noise floor.** Baseline twice, any lossy variant three times, interleaved.
4. **Build a quality measure before more routing work.** Teacher forcing in RAM: KL and top-1 agreement against exact routing, with random-swap and drop-the-4th-expert controls. Add a scoring script for the answers.
5. **Better eviction in the pool.** Replay says LRU 66%, recency + frequency 69%, best possible 81% hit rate at today's pool size.
6. **Pool-aware routing, the gentle way.** Add a bonus to in-pool experts and re-rank, never touching the top one or two picks. Measure against step 4.
7. **Overlap reads with compute** (read-ahead, then run-ahead). Spare threads fetch while the cores compute. For 120b this drops the hit rate needed for 2 tok/s from 74% to about 66%.
8. **Rent a 128 GB CPU machine for a few hours.** Record the expert reuse curve for 120b and V4 Flash, and V4 Flash in-RAM speed at 6 threads. This decides whether the end goal stands. Cost not checked yet (Sakthi to look).
9. **Thread sweep in RAM** at 6, 8 and 12 threads. A few minutes; settles whether hyperthreads help.
10. **Apply the NVMe power-state parameter** and check `dmesg` for resets after each suite. Needs sudo.

Offered and not yet decided: put the feasibility formulas into `tools/` as a script that takes a model config and a pick trace.

## Reading list

Notes on each are in the review, under "Reading list".

Direction 1 (expert loading), in reading order:

1. Mixture of Cache-Conditional Experts, https://arxiv.org/abs/2412.00099. Closest to this setup; the gentle routing rule in step 6 comes from it.
2. CECAR, https://arxiv.org/abs/2611.20119. Routing and eviction as one problem; how to test quality with a simulated cache.
3. llama.cpp discussion #28187 and PR #26003. Counter-evidence to the pool, and file layout with each expert contiguous.
4. HOBBIT, https://arxiv.org/abs/2411.01433. On a miss, use a low-precision copy.
5. Fate, https://arxiv.org/abs/2502.12224. Predicting later layers' experts.

Direction 2 (the maths): no reading list has been built yet. The only material so far is https://github.com/alesha-pro/llm.asm, compared on 29 Nov: `shared/matmul.asm` (prefetch in the matrix kernel), `shared/threads.asm` with its issue #38 (idle threads spinning), `scripts/verify_ref.py` (parity check against a reference). It runs a 0.6 GB dense model in RAM, so only the kernel ideas carry over.

## Decisions waiting on Sakthi

- **Rental budget** for step 8.
- **Storage for 120b.** The 63 GB file needs the 149.5 GB "Second drive" partition mounted (sudo; contents not inspected).
- **Focus box for 120b and V4 Flash.** The 2 cores / 4 GB box was decided for 20b only.
- **End-goal target:** keep 2 tok/s as the stretch, or restate it as 1 tok/s.

## Where everything lives

| What | Where |
|---|---|
| Working copy (scripts run here) | `~/gpt-oss` on the ThinkPad (`<thinkpad-host>`, Tailscale) |
| Clone | `~/thinkpad-inference` on the Mac, remote `<thinkpad-host>:gpt-oss` |
| Run data | `prof/suite/` (traces and RAM dumps are kept out of git) |

## Sessions this page was collated from

| Thread | Dates | What it holds | In this repo as |
|---|---|---|---|
| Inferencepad - master | 19-26 Nov | Setup, RAM fault, profiling tools, capped runs, cache-aware routing, expert pool, focus box | LOG.md, PLAN.md, commits up to `791e42a` |
| InferencePad 1 (fork of master, 25 Nov) | 25-26 Nov | Brainstorm on what to do during a miss, run-ahead analysis, experts-per-token test | LOG.md, PLAN.md, commits `c9bb9d6` to `1d70ea5`, `e768bec`, `b3bb1fd`, `5301174` |
| InferencePad 0 | 26-27 Nov | Independent review of the above, feasibility maths, replay at small cache sizes, reading list | docs/review-2026-11-26.md (new on 27 Nov; it had not been saved anywhere) |

Thread ids, for T3 Code: master `9025ad15-9e02-4744-a9e9-79d8fe109742`, InferencePad 1 `4ad753d4-8301-44cd-bfe9-62b52217d254`, InferencePad 0 `c6abb53b-f28e-49a8-bb64-64fe9bc6dfcb`.

## Keeping this page current

At the end of a working session: add the LOG.md entry, update the status tables in PLAN.md if an item got a run, then update "Numbers that matter" and "Next steps" here.
