# Status

Last updated: 7 Dec 2026 (next steps 1 to 3 and the numbers of 6-7 Dec; the rest is as of 1 Dec). Read this first; it is the one page that says where the project stands and what comes next.

| For | Go to |
|---|---|
| How to run an experiment, tools, rules, how we work | [README.md](README.md) |
| Every idea with who proposed it, what was tested, the result | [PLAN.md](PLAN.md) |
| Dated measurements | [LOG.md](LOG.md) |
| How one token runs through the model, glossary | [docs/how-it-works.md](docs/how-it-works.md) |
| Sakthi's questions and ideas, in their own words, with answers | [docs/questions.md](docs/questions.md) |
| Things to read, and what each adds | [docs/reading.md](docs/reading.md) |
| Independent review of 26 Nov (frozen record) | [docs/review-2026-11-26.md](docs/review-2026-11-26.md) |

## Goal and what counts as success

- **Goal:** DeepSeek V4 Flash on this exact ThinkPad at a usable speed. No hardware upgrades.
- **Stretch target:** "a couple of tokens per second". The review puts a realistic V4 Flash figure nearer 1 token/sec, and even that needs a 42-50% hit rate the 20b data cannot confirm. Whether to restate the target is an open decision.
- **What Sakthi wants to validate (26 Nov):** "I want to validate being able to run with mem at 10%". V4 Flash's smallest file leaves room for about 10% of its experts in RAM, so this is the end goal expressed as a cache size.
- **Scope:** single user, one device. A many-users setup (the school with 100 students idea) is a different problem: with many users nearly every expert is in use at every step, so the "few experts per token" advantage disappears. It stays a paper sizing exercise.

## Where things stand

- **Model in use:** gpt-oss-20b only. gpt-oss-120b and V4 Flash have not been downloaded or run.
- **Original phases (Sakthi, 19 Nov):** about a week understanding and profiling a 120b-size model, a week trying improvements, then DeepSeek in 3-4 weeks.
- **What changed:** on 21 Nov the tricks were moved onto a RAM-capped 20b first, because a 20b run takes minutes and every 120b experiment starts with a 63 GB file. All work from 19 to 26 Nov has been on 20b. 120b has slipped accordingly.
- **Focus box for 20b:** 2 cores / 4 threads + 4 GB RAM (`tools/suite.sh` defaults). In-RAM runs are the reference only. Which real device this box stands for was asked and never answered.
- **The expert pool is the platform.** Sakthi's decision of 25 Nov: "build a layer that decides/controls which experts to keep, and which to pull. Once custom layer built, we can optimise and play around here." Eviction, parallel reads, read-ahead, run-ahead and pool-aware routing are all settings on that one layer (`patches/apply_pool.py`).

## The two directions

Sakthi, 26 Nov: "my plan is to optimise loading experts part really well, and then when I get to v4 flash, I will explore optimising the math".

Time per token splits into two terms (variables in "The model" below): `T = Tc + (1 - h) * E / R`.

| | Direction 1: expert loading | Direction 2: the maths |
|---|---|---|
| Term it shrinks | `(1 - h) * E / R`, the wait for experts not in RAM | `Tc`, the compute time |
| Levers | Raise hit rate `h` (eviction, pool-aware routing, read-ahead). Raise read speed `R` (direct reads, file layout). Hide reads behind compute (run-ahead, spare threads fetching) | Faster kernels, prefetch, huge pages, thread count. Not yet researched; see docs/reading.md |
| Worked on with | gpt-oss-20b under the 4 GB cap, now | DeepSeek V4 Flash, once reached |
| Why that order | Loading is the larger cost on all three models, and the pool, eviction and prefetch code carry over unchanged | On V4 Flash compute is 42-64% of a 2 tok/s budget, so it caps speed at 3-4.7 tok/s whatever the cache does |

- **A lever that cuts both terms:** fewer experts per token (V4 Flash uses 6; dropping to 4 cuts both the maths and the bytes to read). It changes the output and has not been tested.
- **Where the time goes on capped 20b today** (4 GB, Linux page cache, share of thread time, 25 Nov): about 12-18% model maths, about 28% Linux moving pages in and out, about 54% waiting on SSD reads. The pool removed almost all of the Linux share.
- **Two conditions the review attached to this order.** Sakthi has not replied to them, so they are advice, not agreed:
  1. Get the V4 Flash expert-reuse curve from a rented machine before investing months in loading. If reuse is poor, the only fix is lossy routing, which is a different project.
  2. Measure V4 Flash compute on the same rental. Its speed ratio to 20b on that box carries over to the laptop and says how much direction 2 has to deliver.
- **Design rule from the review:** build the loader so reads run while the cores compute. On V4 Flash this roughly doubles the time available for reads at 2 tok/s.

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

Night of 6-7 Dec, all 10 prompts, same box, 15 suites (LOG.md, 7 Dec). Text identical to in RAM in every lossless suite. Speeds rose through the night, so read each row as a range:

| Run | Tokens/sec, in the order run | Prompt processing | SSD read per token |
|---|---|---|---|
| In RAM | 7.43, 7.14, 8.01 | 7-8 s | 0 MB |
| 4 GB, Linux page cache | 0.79, 0.81, 0.90 | 33-43 s | 564 MB |
| 4 GB, own expert pool (2,800 MB) | 1.16, 1.32, 1.71 | 24-31 s | 495 MB |
| 4 GB, Linux, cache-aware routing, margin 0.5 | 1.36, 1.41, 1.51 (without two looping prompts) | 35-39 s | 237-292 MB |
| 3 threads instead of 4 | in RAM 7.79 (4 threads right after: 8.01); pool 1.66 (4 threads right before: 1.71) | | |

Pool against plain Linux in the three pairs run back to back: 1.47x, 1.63x, 1.90x.

6 Dec afternoon, with the server's prompt cache still on (LOG.md): in RAM 7.62 tok/s; 4 GB Linux 0.90; 4 GB pool 0.77 (1.59 on the first prompt, 0.53 by the sixth). Kept as the record of what the prompt cache does.

Machine constants: SSD about 1.3 GB/s with direct 4.2 MB reads when cool, a quarter of that when hot (measured, 6 Dec). RAM delivers about 26 GB/s during generation (calculated from 11.2 tok/s x 2.3 GB per token, not measured).

## What is established

- 87% of the 20b file is expert weights. Under a 4 GB cap the expert step is 91% of generation time; about a third of that was Linux page handling and the rest waiting on the SSD.
- The expert pool (own slots, direct reads, LRU) is 1.5 to 1.9 times plain Linux at 4 GB with unchanged output on all 10 prompts (three back-to-back pairs, 6-7 Dec; 2.0 times on P6 alone on 25 Nov). The gain came from removing Linux page handling, not from smarter eviction.
- The same configuration does not repeat in speed: over one night in RAM moved 12%, plain Linux 14% and the pool 47%, always upward as the night went on. A difference only counts between suites run back to back.
- 3 threads give the same speed as 4, in RAM and with the pool (3% apart, back to back).
- llama-server's own prompt cache (`--cache-ram`) starves the pool at 4 GB; the suite turns it off.
- Fewer cores cost little: 6 cores to 2 cores took in-RAM speed from about 11 to 9.3 tokens/sec.
- Parallel reads add almost nothing (2.13 against 2.09 tokens/sec).
- Always using 6 or 8 experts per token, in RAM, keeps answers correct on the 10 prompts, shows no gain, and costs 24% / 39% of speed.
- A run on stand-in experts predicts 94.8% of the exact run's picks. That figure is an upper bound (see the review).

## What is not established

- **How fast the 4 GB runs really are, and what the SSD could do if kept cool.** The SSD slows down when hot (284 MB/s at 66 C against 1.1 GB/s at 51 C, 6 Dec). In every capped suite of 6-7 Dec it read 67-68 C for the whole run while its throughput still rose through the night; the reading that it slows itself to hold that temperature is not tested, and room temperature was not logged. The 25 Nov pool figure (2.20 tok/s on P6) has not been reached again: P6 ran 1.34 to 1.77 with the pool. Cooling the drive is untested (fan control needs sudo).

- **Quality of cache-aware routing.** Eight answers were read by hand and one had a factual reversal. There is no scoring script. Margin 0.5 does not repeat: three runs on 6-7 Dec gave three different texts on all 10 prompts, and 2 of the 30 answers were lost to a reasoning loop that ran to the token cap. Its speed was about level with the lossless pool (1.07x and 1.17x).
- **What drives the drift.** Speeds rose through the night in every configuration. SSD heat is the suspect for the capped runs and CPU clock for in RAM (7.14 tok/s at 2,985 MHz, 8.01 at 3,520 MHz). The platform profile was switched from `balanced` to `performance` at 21:02 on 6 Dec, mid-queue; its own effect is not separated from time of night.
- **Whether the 4 GB cap flatters the pool.** A cgroup cap makes the faulting thread do its own reclaim, which may make the Linux baseline look worse than a truly full machine would. The pool also uses huge pages while the Linux runs use 4 KB pages.
- **Whether 20b's expert reuse carries over.** This is the premise most likely to fail: V4 Flash is trained with explicit load balancing, which pushes expert usage toward uniform. The 20b data puts the V4 Flash hit rate anywhere from 17% to 89%.
- **Sakthi's actual extra-experts idea.** Only "always 6 or 8" was tested. The narrower version (extras only when already in RAM, inside the pool) and its cost under the 4 GB cap are untested, and showing a benefit needs a harder prompt set.
- **Whether in-RAM speed is at the hardware limit.** The 26 GB/s is calculated. llama.cpp may leave 10-25% on the table (llm.asm comparison, 29 Nov), and idle threads spinning may distort the 2-vs-4-thread result (3 against 4 threads showed no difference on 7 Dec).
- **Unexplained:** model CPU time rises under the cap and again with the pool (510 to 774 to about 1,600 ms per token; spinning threads is a guess). The 12 GB pool control ran slower than the 4 GB run.
- **The cause of the RAM corruption.** memtest86+ passed. 640 MB is excluded at boot as a workaround.
- **SSD dropouts.** The NVMe power-state kernel parameter was never applied (needs approval).

## The model: what to hit and what to expect

Sakthi, 26 Nov: "this math needs to be formalised more. Num of experts in model, size per expert, memory expert can handle, algo efficiency etc etc". Source: the review's "Feasibility model". Checked once: on the 20b pool run it predicts 0.413 s per token against 0.426 s measured.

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

**Everything is arithmetic except `h`. That is where "algo efficiency" lives.** `h` depends on the eviction policy, the cache size, and how the real model reuses experts. Each lossy lever changes one term: cache-aware routing raises `h`, fewer active experts shrinks `E`, reads overlapped with compute shrink the read term.

| | 20b at 4 GB | 120b | V4 Flash (82.5 GB quant) |
|---|---|---|---|
| `L` x `N`, `k` | 24 x 32, 4 | 36 x 128, 4 | 43 x 256, 6 |
| `s` | 13.2 MB | 13.2 MB | ~6.9 MB |
| `E` | 1.27 GB | 1.90 GB | 1.78 GB |
| `D + W` (implied by `C`, not stated in the review) | ~1.2 GB | ~3.7 GB | ~6.2 GB |
| Dense bytes touched (implied by `Tc`) | ~1.0 GB | ~1.2 GB | ~3.7 GB |
| `C` | 216 | ~757 | ~1,090 |
| `f` | 28% | 16% | 10% |
| `d` | 2.25 tokens | 5.3 tokens | 4.2 tokens |
| `Tc` | 0.09 s | 0.12 s | 0.21 s (scaled by bytes) to 0.32 s (scaled by active parameters) |
| `h*` for 1 tok/s | - | 40% | 42-50% |
| `h*` for 2 tok/s | - | 74% | 79-87% |

What to expect for `h`, from replaying the 20b pick traces (all 10 prompts, exact routing):

| Cache size on 20b | LRU | Recency + frequency | Best possible |
|---|---|---|---|
| 28% of experts (216 slots, today) | 66% | 69% | 81% |
| 16% (123 slots, the 120b share) | 46% | 49% | 58% |
| 10% (77 slots, the V4 Flash share) | 17% | 35% | 41% |

- **Matching by share `f` is pessimistic.** A 20b token uses 96 experts, so a 77-slot cache cannot hold even one token's worth and LRU thrashes. V4 Flash at 10% would hold about four tokens' worth.
- **Matching by depth `d` is optimistic.** It gives 94% for 120b and 89% for V4 Flash, but assumes an expert used a few tokens ago is as likely to be reused as on 20b. With 128 or 256 experts per layer, reuse is less likely.
- **The truth sits between,** and the gap is too wide to settle from 20b. For 120b the needed 74% falls inside the range; for V4 Flash the needed 79-87% is at the top of it.
- **Policy matters more as the cache shrinks.** At 28% the best possible rule is 15 points above LRU; at 10% it is 24 points above, and recency + frequency doubles LRU.
- **What settles it:** one curve from the real model, how many tokens ago each picked expert was last used. On 20b: 42% on the previous token, 69% within four, 84% within eight, 91% within sixteen.

## End-goal arithmetic

V4 Flash figures are derived from configs and scaling, not measured. They assume the smallest file (82.5 GB, 1-bit class), which is the optimistic case: the original model stores experts at 4 bits, so anything below about 155 GB is a real quality cut, and a bigger file means fewer experts fit and each miss costs more.

| | gpt-oss-120b | DeepSeek V4 Flash |
|---|---|---|
| Ceiling: speed with zero SSD reads | ~8 tok/s | ~3 to 4.7 tok/s |
| Floor: speed with every expert read from SSD | 0.63 tok/s | 0.59 tok/s |
| Hit rate needed for 1 tok/s | 40% | 42-50% |
| Hit rate needed for 2 tok/s | 74% | 79-87% |
| Share of experts that fit in RAM | ~16% | ~10% |
| 2 tok/s | borderline | implausible without lossy changes |

The ceiling is not reachable: it needs the whole model in RAM, and V4 Flash is 82 GB against 13.7 GB. Real speed sits between floor and ceiling, set by the hit rate. The V4 Flash ceiling also assumes a 1-bit quant runs as fast per parameter as the 4-bit one, which is unverified and probably generous. One outside figure: a guide reported 5.6 tok/s for V4 Flash on a 16-thread Xeon with the whole model in 123 GB of RAM.

## Next steps, in order

| # | Implement | Learn |
|---|---|---|
| 1 | **Done 6 Dec** (LOG.md): date fixed to 2026-11-26 in the template; P4 reworded (it was stuck repeating one phrase, so no token cap would have helped); default cap now 1,000 tokens. Was: **Fix the prompt set.** Pin the date in the template; raise the token cap until every prompt answers (P2 and P4 produce no answer today; P4 fails even at 1,000 tokens) | Whether runs on different days can be compared at all |
| 2 | **Done 6-7 Dec** (LOG.md): text is identical on all 10 prompts for Linux and for the pool; the pool is 1.5 to 1.9 times Linux in three back-to-back pairs. Was: **All 10 prompts in the focus box** on three profiles: in RAM, 4 GB Linux, 4 GB pool. About an hour | Whether "same text" holds for the pool beyond P6 |
| 3 | **Done 7 Dec** (LOG.md, queue `nf2`, 15 suites): the same configuration moves 12-14% between runs and up to 47% over a night, so only back-to-back differences well above 15% count; margin 0.5 does not repeat; 3 threads equal 4. Was: **Noise floor.** Baseline twice, any lossy variant three times, interleaved. Add a `-t 3` run to check for spinning threads | How big a difference has to be before it means anything |
| 3b | **Cool the SSD.** Read test and one pool suite with the fan on automatic and at full speed, temperatures logged; if the fan does not reach the drive, try airflow under the laptop. Needs sudo for fan control (commands given 6 Dec) | Whether the capped speeds are held down by a hot drive, and by how much |
| 4 | **Quality measure for lossy changes.** Sakthi's bar (25 Nov): compare experts picked against the baseline, and "high level correctness ... is good enough". The review asks for more: KL and top-1 agreement under teacher forcing, with random-swap and drop-the-4th-expert controls. Which bar applies is an open decision | How to tell that a routing change hurt |
| 5 | **Better eviction in the pool.** Recency + frequency first; llama.cpp's GPU expert cache (`--moe-cache-mib`) already has such a rule to imitate | How much `h` moves at 216 slots, and at 77 slots where the rule matters most |
| 6 | **Pool-aware routing, the gentle way.** Bonus on in-pool experts, re-rank, never touch the top one or two picks. Deliverable: the speed-against-quality curve Sakthi asked for on 22 Nov, one point per setting (margins 0, 0.1, 0.25, 0.5, 1.0; only 0.1 and 0.5 have ever run) | The trade-off, seen directly |
| 7 | **Overlap reads with compute.** First test the read-ahead guess on the pick logs; a wrong guess costs twice (a wasted read and possibly an evicted expert). Then build read-ahead, then run-ahead | Whether reads can hide behind compute; for 120b this drops `h*` at 2 tok/s from 74% to about 66% |
| 8 | **Prompt processing at 4 GB.** Sakthi, 25 Nov: "will optimise that next". 33-43 s on Linux, 24-31 s with the pool, 7-8 s in RAM (suite means, 6-7 Dec, hot SSD). First tests: one batch instead of three, save the processed prompt prefix, keep the server running | Why each prompt batch behaves like a full pass over the file |
| 9 | **Rent a 128 GB CPU machine for a few hours.** Record the reuse curve for 120b (757 slots: LRU below 40% kills 1 tok/s, 74% or above confirms 2 tok/s) and V4 Flash (1,090 slots: 42-50% for 1 tok/s, 79-87% for 2). Run V4 Flash in RAM on 6 threads. Needs a reuse-distance mode in `tools/replay.py` first | Whether the end goal stands. The review advises doing this before steps 5-7; see decisions |
| 10 | **In-RAM checks:** thread sweep at 6, 8, 12 threads, and 2, 4, 6 threads at 4 GB. Measure real memory bandwidth. Extra baselines `--load-mode dio` and `--lazy-mode` | Whether hyperthreads help, whether 26 GB/s is the real ceiling, whether plain llama.cpp flags match the pool |
| 11 | **Apply the NVMe power-state parameter** and check `dmesg` for resets after each suite | Whether the SSD dropouts stop |

## Decisions waiting on Sakthi

- **When to rent** (step 9): after the 20b loading work as listed, or first, as the review advises. Also the budget; cost not checked yet (Sakthi said they would look).
- **Quality bar for lossy changes** (step 4): keep "high level correctness is good enough", or adopt the review's stricter measure.
- **End-goal target:** keep 2 tok/s as the stretch, restate it as 1 tok/s, or take the fallback from 19 Nov: find the largest model that still reaches 1-2 tok/s.
- **How to validate "10% memory".** 20b at 10% is 77 slots, less than one token's worth, so 20b cannot represent it. Options: 20b at a matched depth (about 400 slots), or only on the real model's trace.
- **Which V4 Flash file.** Every V4 Flash number here assumes the 82.5 GB one.
- **Sudo approvals asked and never answered:** installing `perf` and `bpftrace` (asked 22 and 25 Nov; mostly moot now the pool cut Linux time to 24 ms per token), the NVMe boot parameter (asked 22 Nov), mounting the "Second drive" partition. Fan control (`thinkpad_acpi fan_control=1`, then full speed) for the SSD cooling test: asked 6 Dec, commands given, not run.
- **Storage for 120b.** The 63 GB file needs the 149.5 GB "Second drive" partition (contents not inspected). Sakthi offered to remove the partition; the advice was to leave partitions alone and reformat to ext4 later. Download is about 4.5 hours at the measured 4 MB/s.
- **Focus box for 120b and V4 Flash.** The 2 cores / 4 GB box was decided for 20b only.
- **Feasibility script.** Offered 26 Nov, not answered: the model above as `tools/` script taking a model config and a pick trace.

## Where everything lives

| What | Where |
|---|---|
| Working copy (scripts run here) | `~/gpt-oss` on the ThinkPad (`<thinkpad-host>`, Tailscale) |
| Clone | `~/thinkpad-inference` on the Mac, remote `<thinkpad-host>:gpt-oss`; also the T3 project "InferencePad" |
| Run data | `prof/suite/` (traces and RAM dumps are kept out of git) |

## Sessions this page was collated from

| Thread | Dates | What it holds | In this repo as |
|---|---|---|---|
| Inferencepad - master | 19-26 Nov | Setup, RAM fault, explanations of how the model runs, profiling tools, capped runs, cache-aware routing, expert pool, focus box | LOG.md, PLAN.md, docs/how-it-works.md, commits up to `791e42a` |
| InferencePad 1 (fork of master, 25 Nov) | 25-26 Nov | Sakthi's five questions, what to do during a miss, run-ahead analysis, experts-per-token test | LOG.md, PLAN.md, docs/questions.md, commits `85d0075` to `1d70ea5`, `e768bec`, `b3bb1fd`, `5301174` |
| InferencePad 0 | 26-27 Nov | Independent review, feasibility model, replay at small cache sizes, reading list, the loading-then-maths order | docs/review-2026-11-26.md, docs/reading.md, this page |

Thread ids, for T3 Code: master `9025ad15-9e02-4744-a9e9-79d8fe109742`, InferencePad 1 `4ad753d4-8301-44cd-bfe9-62b52217d254`, InferencePad 0 `c6abb53b-f28e-49a8-bb64-64fe9bc6dfcb`.

The first collation (27 Nov) was made from summaries and missed Sakthi's own statements. On 1 Dec the three threads were re-read in full and the gaps filled.

## Keeping this page current

At the end of a working session, go through the session's user messages one by one, not a summary of them. Each one lands somewhere or is consciously dropped:

| In the session | Goes to |
|---|---|
| A measurement or run | LOG.md, dated, with the command |
| An idea, or a test of one | PLAN.md idea table (who, what exactly was tested, what was not) and docs/questions.md |
| A question Sakthi asked | docs/questions.md; the explanation itself in docs/how-it-works.md |
| A goal, target, order of work or decision | This page, quoted, with the date |
| A question put to Sakthi with no reply, or an offer not taken up | "Decisions waiting on Sakthi" |
| A paper, repo or link | docs/reading.md |
| A command, path or workaround | README.md |

Then update "Numbers that matter" and "Next steps" here, and commit.
