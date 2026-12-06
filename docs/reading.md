# Reading

Everything to read for this project, from all sessions. Last updated: 1 Dec 2026.

What the papers are for (review, 27 Nov, answering Sakthi's "What does the reads provide me?"): "Mostly they don't propose ideas you lack. You and the agent independently arrived at the main ones. What they give you is measured quality numbers, design details that differ from yours, and negative results that save you building things."

If there is time for only one, read number 1. If two, add number 3, since it argues against the expert pool that was just built.

## Direction 1: expert loading

| # | Read | What the project already has | What it adds | How closely checked |
|---|---|---|---|---|
| 1 | **Mixture of Cache-Conditional Experts**, https://arxiv.org/abs/2412.00099 | Swap a missing expert for an in-RAM one when scores are within a margin | The closest setup to this one: llama.cpp on CPU, LRU expert cache, no retraining. A softer rule (bonus on in-RAM scores, re-rank, never touch the top one or two picks) and the full curve of bonus against miss rate against quality. Its "2x" is against an LRU expert cache, not against plain mmap | Abstract and key passages |
| 2 | **CECAR** (Cache & Expert Co-Aware Routing), https://arxiv.org/abs/2611.20119 | Routing and eviction as two separate pieces | Treats them as one problem: routing toward cached experts keeps them hot, so the cache gets stuck on them. Reports plain "is it in RAM" routing drifting from exact output after about 23 tokens, which matches what was seen here. Shows how to test quality with a simulated cache at full in-RAM speed. Reports 72-80% hit rate for best-possible eviction on exact routing | Read in full by a review worker |
| 3 | **llama.cpp discussion #28187 and PR #26003**, https://github.com/ggml-org/llama.cpp/discussions/28187 and https://github.com/ggml-org/llama.cpp/pull/26003 | An own expert pool that beat the kernel's page cache | Counter-evidence: on a 2-core low-RAM box, a userspace direct-read cache lost to plain reads with kernel prefetch hints. A related discussion reports that laying the file out with each expert contiguous made cold reads about 2x faster | Read by a worker. The links were built from reported numbers and nobody has opened them; they may not resolve |
| 4 | **HOBBIT**, https://arxiv.org/abs/2411.01433 | Two choices on a miss: wait, or swap experts | A third choice: use a low-precision copy of the missing expert. Built on llama.cpp. Needs two copies on disk; GGUF stores one precision per tensor. Most relevant once on V4 Flash | Search excerpts only |
| 5 | **Fate**, https://arxiv.org/abs/2502.12224 | Run-ahead: continue with a stand-in, then redo | Predicts later layers' experts without a redo pass. Reports 77-84% accuracy a few layers ahead, an outside number to hold against the 94.8% run-ahead figure | Search excerpts only; read the method section yourself |
| 6 | **arXiv 2512.12990** | - | Caches experts at reduced precision. Listed on 22 Nov as a follow-up to number 1 | Title only |

What the reading changes in the mental model:

- **A miss has four responses, not two:** wait, swap to another expert, use a degraded copy, or drop the expert and blend the rest. One paper (not named in the review) found dropping beats swapping unless the two experts' outputs are similar.
- **Which experts are protected matters more than how many are swapped.** Published quality losses are small only when the top-scoring experts stay fixed.
- **Routing changes what the cache holds, and the cache changes routing.** The replay tool treats the pick trace as fixed, so it cannot see this loop.
- **Read pattern and file layout may matter more than eviction policy** at today's cache size.

Not found in any of them: results on gpt-oss specifically, and routing based on what the operating system has in its page cache. The review's reading of that: this project is ahead of the literature on both, though a handful of searches cannot prove nobody has done it.

## Direction 2: the maths

No reading list has been built for this yet. It is deferred until V4 Flash.

| Read | What it adds | How closely checked |
|---|---|---|
| **llm.asm**, https://github.com/alesha-pro/llm.asm | A hand-written AVX2 engine for a 0.6 GB dense model, always in RAM. Only the kernel ideas carry over: next-row prefetch in the matrix kernel (`shared/matmul.asm:202-266`), the thread pool and its issue #38 (2-20x collapse when idle threads spin), a parity check against a reference (`scripts/verify_ref.py`), and issue #29 as an example of independent verification. Its speed claims are README-only | Source read by a subagent on 29 Nov; nothing built or run |

## Background, listed on 19-20 Nov and not yet read

- llama.cpp mmap / mlock behaviour.
- AirLLM (layer-by-layer loading).
- antirez's DS4 engine.

## V4 Flash sources from 19 Nov

One guide reported 5.6 tokens/sec for V4 Flash on a 16-thread Xeon with the whole model in 123 GB of RAM. The links behind that and the other V4 Flash facts (Friendli, 42ailab GGUF, computingforgeeks, modemguides, vast.ai and others) are in the master thread's 19 Nov messages and were not copied here.

## Built into llama.cpp, worth knowing before building more

Checked on 25 Nov by reading the flags, not by running them:

- `--moe-cache-mib N`: a GPU expert cache using recency plus frequency, fading over about 128 tokens. The rule could be reused for the RAM pool.
- `--load-mode dio`: direct reads. Untested here; a natural extra baseline for the pool.
- `--lazy-mode`: not checked whether it applies to experts.
- `--load-mode mlock`: no use when the model is bigger than RAM.
