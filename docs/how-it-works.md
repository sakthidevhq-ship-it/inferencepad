# How it works: gpt-oss-20b on the ThinkPad

A plain-language walkthrough of what happens when the model answers a question, written from the explanations in the "Inferencepad - master" thread (19-25 Nov 2026).

- **Diagrams:** the two diagrams from the thread ("your" passing through one layer, and the version naming each matrix) exist only as thread attachments. They are not in the repo.
- **Number tags:** *measured* = from a run or from the model file; *calculated* = arithmetic on measured numbers; *assumed* / *illustration* = not checked.
- **Build:** everything is for `gpt-oss-20b-Q4_K_M.gguf` on llama.cpp `b12554`. Step order and matrix names come from `src/src/models/openai-moe.cpp`.
- **Open points:** section 8 lists what was never verified.

## 1. What is in the 11.6 GB file

Measured with `tools/ggufmap.py` (21 Nov).

| Part | Size | Share of file | Read for one generated token |
|---|---|---|---|
| Expert weights (24 layers x 32 experts) | 10,152 MB | 87% | 4 of 32 per layer: 1,269 MB |
| Output matrix (scores every vocabulary entry) | 615 MB | 5.3% | all of it |
| Token embeddings (one row per vocabulary entry) | 398 MB | 3.4% | one row, about 2 KB |
| Attention weights (24 layers) | 409 MB | 3.5% | all of it |
| Routers, biases, norms | about 36 MB | 0.3% | all of it |

Per layer (measured):

| Part of one layer | Size | Used per token |
|---|---|---|
| Attention | 17 MB | all |
| Router | 0.4 MB (a 2,880 x 32 table) | all |
| Experts | 423 MB | 53 MB (4 experts) |

- **One expert** is about 13.2 MB (calculated: 10,152 MB / 768 experts). It is made of 3 matrices of about 4.4 MB each.
- **One generated token reads about 2.3 GB**, roughly 20% of the file. Which 20% changes from token to token, because the router picks different experts.
- **The output matrix is about a quarter** of what each token reads.

Values for the formal model in STATUS.md:

| Input | Value | Tag |
|---|---|---|
| `D`, dense (non-expert) bytes kept in RAM | about 1.0 GB. Attention, router and output weights stayed 99%+ in RAM under the 4 GB cap. | measured, 23 Nov |
| Dense bytes touched per token | about 1,060 MB (615 output + 409 attention + about 36 routers, biases, norms) | calculated from the table |
| `E`, expert bytes per token | 1,269 MB | measured |
| `W`, working memory | Not stated in the thread as a model input. The closest figure is "about 225 MB" for the KV cache plus working lists on a short prompt. | measured, 22 Nov |

The embedding table (398 MB) is dense but barely touched: one row per token. The thread does not say whether the review's `D` includes it.

## 2. One token through the model

The model does not run once per answer. It runs once per token, and each run produces one token.

Sizes (from the model file):

| Thing | Value |
|---|---|
| Width: the list of numbers that represents a token at every stage | 2,880 |
| Vocabulary | 201,088 tokens |
| Layers | 24 |
| Experts per layer / used per token | 32 / 4 |
| Attention heads | 64 |
| Matrix multiplications per layer pass | 17 (4 attention + 1 router + 12 experts) |

Why 2,880: it is OpenAI's design choice. Every weight matrix has 2,880 on at least one side. gpt-oss-120b uses the same width; it is bigger because it has more layers and more experts.

### Step by step

1. **Wrap and tokenise.** The text is wrapped in the chat format (system message, role markers) and split into tokens. No word is ever dropped. "What is your name" became 71 tokens (measured): 4 words plus about 67 tokens of wrapping.
2. **Embedding lookup.** Each token is replaced by its row from the embedding table: a list of 2,880 numbers. This list is what flows through the network. At this point it only means "this word", with no idea what came before.
3. **24 layers.** Each layer has two halves: attention (steps 1-4 below), then router and experts (step 5).
4. **Output matrix.** After layer 24, the final list is compared against all 201,088 rows of the output matrix. That gives one score per possible token, and one is picked.
5. **Repeat.** The picked token goes back in at step 2, until the model emits a stop token.

### Inside one layer

| Step | What happens | Weights used |
|---|---|---|
| 1 | Make a query, a key and a value from the token's list | `attn_q`, `attn_k`, `attn_v` |
| 2 | Compare the query with every stored key to get shares | none, arithmetic only |
| 3 | Blend the stored values in those shares | none, arithmetic only |
| 4 | Reshape the blend back to 2,880 numbers and add it to the token's list | `attn_output` |
| 5 | Router scores 32 experts, the top 4 run, their results are blended and added to the list | router table, 4 experts x 3 matrices |

**Attention (steps 1-4)** is the only place a token gets information from other tokens.

- **Key:** "what I contain". 512 numbers. Saved in the KV cache.
- **Value:** "what I hand over if selected". 512 numbers. Saved in the KV cache.
- **Query:** "what I am looking for". 64 x 64 numbers, one set per head. Used immediately, not saved.
- **The numbers have no readable meaning on their own.** They only mean something through how they are used.
- **A token also looks at itself.** Its own key and value are saved first, then included in the comparison.
- **The proportions are calculated, not chosen.** Training fixed the query and key matrices; at run time the same text always gives the same shares.
- **64 heads:** the comparison runs 64 times in parallel, each head with its own query and its own shares. Joining the 64 blends gives 4,096 numbers, which step 4 converts back to 2,880.
- **Layers read from the same layer.** A token in layer 5 reads what earlier tokens stored in layer 5, not their final result.

**Worked example for steps 2 and 3.** Pretend every list has 2 numbers. The numbers are invented (illustration).

Step 2, compare: multiply position by position and add. `your`'s query is `[1, 2]`.

| Token | Its key | Score |
|---|---|---|
| What | `[1, 0]` | 1x1 + 2x0 = 1 |
| is | `[-1, 0.5]` | 1x(-1) + 2x0.5 = 0 |
| your | `[0, 1]` | 1x0 + 2x1 = 2 |

A function called softmax turns the scores 1, 0, 2 into shares: 24%, 9%, 67%. It makes them positive, makes them add up to 100%, and gives the best match a disproportionately big share.

Step 3, blend: a weighted average of the values.

| Token | Its value | Share |
|---|---|---|
| What | `[10, 0]` | 24% |
| is | `[0, 10]` | 9% |
| your | `[2, 2]` | 67% |

- First number: 0.24x10 + 0.09x0 + 0.67x2 = 3.7
- Second number: 0.24x0 + 0.09x10 + 0.67x2 = 2.2

The blend `[3.7, 2.2]` is added to `your`'s list. It does not replace it.

**Router and experts (step 5)** see only the current token's list, which by now has the blend added.

- **Router:** multiplies the list by a 2,880 x 32 table. That gives 32 scores, one per expert.
- **Top 4 run.** Their scores become the blending weights, so a lower-scoring expert counts for less.
- **32 branches is a fair picture**, with two refinements: four are taken at once, and the choice is remade in every layer for every token. That is 24 separate picks per token (96 experts).
- **The router's choices were learned in training and are fixed.** They decide which 53 MB of each layer gets read.
- **Biases and norms** are small housekeeping numbers. A bias is a constant added after a multiplication. A norm rescales the list so values stay in a sane range.

**Two different "output matrices".** The names are easy to confuse.

| | In the file | Where | What it does |
|---|---|---|---|
| Attention's output matrix | `blk.N.attn_output.weight`, one per layer | Step 4 of every layer | Converts 4,096 blended numbers back to 2,880 |
| The model's output matrix | `output.weight`, one in total, 615 MB | Once, after layer 24 | Converts the final 2,880 numbers into 201,088 scores |

**Embedding against output matrix.** Both have 201,088 rows of 2,880 numbers. The embedding is a lookup of one row (token to list). The output matrix is a comparison against every row (list to token), so all of it is read.

## 3. KV cache, context window, sliding window

**KV cache.** The per-conversation memory that lets earlier tokens be reused.

- **What is saved:** each token's key and value, in each of the 24 layers. That is 24 x 2 x 512 numbers, roughly 50 KB per token.
- **When:** as the token's list enters the layer, before attention runs. The layer's output is not stored; it flows into the next layer.
- **Why it can be reused:** a token's key and value depend only on that token and the ones before it. They never change once computed.
- **How it is used:** for token 100, the model runs the network for that one token only. In each layer it makes one new query, compares it with the 99 stored keys (and its own), blends the stored values, and appends its own key and value.
- **What earlier tokens leave behind:** only their cache entries. The final list of `What`, `is` and `your` is thrown away, because the next token after each is already known.

**Context window.** The maximum number of tokens that can sit in the KV cache at once. Wrapping, prompt, hidden reasoning and answer all count.

| Limit | Value | Set by |
|---|---|---|
| What the model was trained to handle | 131,072 tokens | OpenAI (in the model file) |
| What our server allows | 4,096 tokens | `CTX=4096` in `start.sh` |

A bigger context costs memory (about 50 KB per token) and time (each new token compares against every cached token in every layer). Measured on P1: 90 ms per token over the first 700 tokens, 101 ms averaged over 2,068.

**Sliding window of 128.** A separate, per-layer rule. Checked in the source on 21 Nov.

- **Which layers:** every other one. Layers 1, 3, 5 ... 23 are windowed. Layers 2, 4 ... 24 see everything. 12 of each.
- **What it does:** in a windowed layer a token can only look at itself and the 127 tokens before it. Anything older gets a weight of zero.
- **Where it is set:** the file sets `sliding_window = 128`. The every-other-layer pattern is in `src/src/models/openai-moe.cpp` (`load_swa_pattern(ml, 2)`). The cut-off rule is `is_masked_swa` in `src/src/llama-hparams.h`.
- **Two KV caches:** a full-size one for the 12 full layers and a small one for the 12 windowed layers, where entries older than the window are discarded.
- **Do not confuse the two:** the sliding window is how far back 12 layers look. The context window is how many tokens exist to look back at.

## 4. Prompt processing, generation, and reasoning tokens

A **run** is one pass through all 24 layers. It can carry many tokens, as long as all of them are known in advance.

| | Generation run | Batched run (prompt) |
|---|---|---|
| What goes in | 1 list of 2,880 numbers | A table: one row of 2,880 numbers per token |
| Query, key, value matrices | Applied to the 1 list | Applied to every row; all keys and values are saved |
| Comparing query with keys | Against all earlier tokens in the cache | Each row against earlier rows and itself, never later rows |
| Router and experts | Picks 4 experts | Each row picks its own 4 |
| Output matrix | Run, to pick the next token | Run only for the last row |

- **Same result as one by one.** No row can look at later rows, so each token gets what it would have got in its own run.
- **Faster per token.** The weights are fetched once and used for every row. Measured in RAM: about 29 ms per prompt token against 84 ms per generated token.
- **Generation cannot be batched.** The input to run N+1 is the token picked at the end of run N.
- **The first generated token comes out of the last prompt run.**

Run counts (measured):

| Request | Prompt | Generation | Total |
|---|---|---|---|
| "What is your name" (22 Nov) | 71 tokens | 71 tokens, about 10 of them the visible answer | 142 tokens x 24 layers = 3,408 layer passes; about 58,000 matrix multiplications (calculated) |
| P1, cut at 700 tokens (22-23 Nov) | 76 tokens in 3 batches of 61, 11 and 4 | 700 tokens in 699 runs | 702 runs |

Timeline for "What is your name", cold start, `--no-repack`, everything in RAM (measured):

| Time | What happens |
|---|---|
| 0.0 - 9.9 s | Load: 11.1 GB read from the SSD at about 1.1 GB/s |
| 9.9 - 12.0 s | Prompt: 71 tokens together, 2.11 s |
| 12.0 - 17.7 s | Generation: 71 tokens, 82 ms each, 5.71 s |

**Time to first token = load time + prompt time.** No generation run is in it.

| P1 (measured, 22 Nov) | In RAM | 4 GB cap |
|---|---|---|
| Load | 9.7 s | 16.3 s |
| Prompt (76 tokens, 3 runs) | 2.2 s | 21.3 s |

On 25 Nov, prompt processing at 4 GB took 28-32 s for 84-103 token prompts, against about 3 s in RAM. The expert pool cut it to about 15 s on P6 (30.2 s to 15.2 s).

**Reasoning tokens.** gpt-oss writes hidden thinking before its answer.

- **They are ordinary generated tokens**, with the same runs and the same cost.
- **Markers:** the model writes a marker token for "analysis", then its reasoning, then a marker for "final", then the answer.
- **The server splits on the markers.** Reasoning goes to `reasoning_content`, the answer to `content`.
- **Why reasoning helps:** it stays in the KV cache, so answer tokens look back at it like any earlier text.
- **Length:** the wrapping carries a line like "Reasoning: medium". It is a hint the model was trained on, not a hard limit.
- **Effect on waiting:** P1 capped at 700 tokens was still in analysis at the cap. `content` was empty after 63 s in RAM. The full response was 2,068 tokens in 209 s in RAM, and an estimated 24 minutes at 4 GB (2,068 x 0.70 s, calculated).

## 5. RAM, SSD, the cap, and where a capped token's time goes

**When the model fits in RAM.** The SSD is only used at load. With `--no-repack`, llama.cpp memory-maps the file: the weights sit in Linux's page cache and are read from there, read-only. The server's own memory is small (KV cache and working lists).

**Without `--no-repack`** (the default), llama.cpp makes a private 10 GB copy of the expert weights in a rearranged layout. On this laptop that pushed about 3 GB into swap. All capped work uses `--no-repack`.

**Page cache.** Linux keeps file data in RAM in 4 KB pieces called pages. It knows nothing about layers, experts or tokens.

- **Loading:** when a calculation touches a page that is not in RAM, Linux pauses that thread, reads the page from the SSD, and resumes it. It also reads some neighbouring pages on a guess (read-ahead).
- **Eviction:** when RAM is full, Linux drops pages that were not used recently. Pages used repeatedly are protected for longer.
- **Eviction is free.** The page is an exact copy of what is on the SSD, so Linux just forgets it. Nothing is written.
- **This is not swap.** Swap means writing memory out to the SSD to make room. It is switched off for capped runs. Model pages are only ever read in and forgotten.

**The RAM cap.** A kernel feature (cgroups) limits how much RAM the server's group may use, page cache included. `tools/suite.sh` sets `MemoryMax` with swap off. A capped 20b behaves like a model that does not fit: at 4 GB, only about a quarter of the expert weights fit.

What Linux does with 4 GB (P1, 700 tokens, measured 22-23 Nov):

| Observation | Value |
|---|---|
| Layer-and-token combinations that read from the SSD | 99.3% |
| Read per token from the SSD (median) | 445 MB of about 1,270 MB needed |
| Expert state when needed: fully in RAM / partly / not at all | 36% / 50% / 14% |
| Attention, router, output weights in RAM | 99%+ of their bytes, about 1.0 GB |
| Same expert as the previous token (42% of picks): fully in RAM | 71% |
| Expert last used 5 or more tokens ago: fully in RAM | never |

- **Dense weights stay on their own.** Every token touches them, so they always look recently used.
- **"Partly in RAM" is the commonest state** because Linux evicts pages, not whole experts.
- **Recency decides.** An expert stays fully in RAM for only a couple of tokens after it is used.

**Where a capped token's time goes.** The story was corrected twice.

| Date | Claim | Status |
|---|---|---|
| 22 Nov | 91% of generation time is the expert step | Measured, still true. It is the whole step, not only waiting. |
| 25 Nov, morning | About 85% is waiting on the SSD | By subtraction (expert step 441 s of 491 s capped, 30 s in RAM). Overturned the same day. |
| 25 Nov, later | Waiting is only about half. Linux's own page handling is the other big cost. | Measured with CPU and stall counters. Current. |

The corrected split, per generated token at 4 GB with Linux in charge (measured 25 Nov):

| | All 10 prompts, 6 threads | P6, focus box (2 cores / 4 threads) |
|---|---|---|
| Tokens/sec | 1.31 | 1.09 |
| CPU in the model's own maths | 811 ms (535 ms in RAM) | 596 ms (428 ms in RAM) |
| CPU inside Linux (bringing pages in, pushing pages out) | 1,343 ms (3 ms in RAM) | 1,000 ms (2 ms in RAM) |
| Share of thread time on the CPU | 47% | not in the log table |
| Every thread stalled on SSD reads | 47% | 55% |
| SSD read | 510 MB | 506 MB |

As shares of thread time (6-thread run, calculated; STATUS.md gives the same split): about 12-18% model maths, about 28% Linux page handling, about 54% waiting on SSD reads.

- **Two costs, not one:** the reads, and the page handling around them. Linux's CPU cost is about 2.5 ms per MB read (calculated).
- **The expert pool removes the second cost.** The server keeps experts in its own slots, reads them directly from the SSD, and drops the one used longest ago. Linux CPU fell to 24-31 ms per token and speed about doubled, with the same text on P6. The pool still read about 420 MB per token.

For comparison, in RAM (P1, measured 22 Nov): 22% attention, 2% router, 52% experts, 24% output matrix. That is close to the split by bytes read, which supports "generation is limited by how fast RAM can be read". It is not proof.

## 6. Reading the two charts

### The profile image (P1 at 4 GB, 22 Nov)

File: `prof/p1-4g/profile.html` (open in a browser). Top to bottom:

1. **Four tiles.** Headline numbers for the 4 GB run, with the in-RAM value underneath.
2. **"Where the 8.8 minutes went".** One bar for the session: load (orange), the 3 prompt runs (green), the 699 generation runs (blue).
3. **"Time for each generated token".** One thin bar per generation run, in order. Height is the time for that run. The dashed line is the same run in RAM (84 ms).
4. **"Time by step".** All 699 runs added up and split by step. Blue is 4 GB, grey is in RAM. Only "Experts" grows much.
5. **"Time per layer".** The average run split across the 24 layers. Early layers lose more: 33 MB per token from the SSD in layer 1, 11 MB in layer 24.
6. **The heatmap.** Columns are the 699 runs, rows are the 24 layers. Each cell is how much that layer read from the SSD in that run. Blue nearly everywhere means there were no "free" layers or tokens.

Caution: the thread first described the gap between a bar and the dashed line as "time spent waiting on the SSD". After the 25 Nov correction, read it as "extra time caused by the cap": waiting plus Linux page handling.

### The expert chart (P1 at 4 GB, 23 Nov)

File: `prof/p1-4g-experts/experts.png`. Redo for another run with `tools/experts.py <run dir>`.

- **Top, grid of squares:** which experts got used. Rows are layers 1-24, columns are experts 0-31. Darker means picked by more of the 699 tokens; white means never. The darkest was picked for 551 of 699. Each row has a few dark squares. 66 of the 768 were never picked.
- **Middle, bars by "how long ago":** whether an expert was in RAM when needed, grouped by when that layer last used it. Dark blue = all in RAM, light blue = part, grey = none. The number on the right is how common the case is. Dark blue shrinks fast going down.
- **Bottom, bars by kind of weight:** the same three colours per kind. Experts are fully in RAM 36% of the time; attention, routers and output matrix 84-94%. The number on the right is how much one token needs.
- **Together:** a few experts do most of the work. Linux does not know that and keeps only what was touched recently. So experts keep getting dropped and re-read while everything else stays.

A third view, `prof/suite/view-summary.png`, is the table of numbers Sakthi asked for on 25 Nov. Print it for any runs with `tools/summary.py <baseline run> <run>...`.

## 7. Glossary

| Term | Meaning |
|---|---|
| Token | A piece of text, roughly a word or part of one. The model reads and writes tokens. |
| Width | The length of the list of numbers that represents a token: 2,880. |
| Embedding | The table that turns a token into its starting list. One row per vocabulary entry. |
| Layer | One attention step followed by one router-and-experts step. There are 24. |
| Attention | The part of a layer where a token reads from earlier tokens (steps 1-4). |
| Query / key / value | Short lists made from a token's list: what it looks for, what it contains, what it hands over. |
| Head | One of 64 parallel copies of the compare-and-blend, each with its own query and shares. |
| Softmax | The function that turns scores into shares adding up to 100%. |
| KV cache | Stored keys and values of every earlier token, per layer. About 50 KB per token. |
| Context window | The most tokens the KV cache may hold. 131,072 trained, 4,096 on our server. |
| Sliding window | Rule that 12 of the 24 layers look back only 128 tokens. |
| Expert | One of 32 small sub-networks in a layer, about 13.2 MB, made of 3 matrices. |
| Router | A 2,880 x 32 table per layer that scores the 32 experts for the current token. |
| Router score | One of those 32 numbers. The top 4 are used and become blending weights. |
| MoE (mixture of experts) | A model built this way: many experts, only a few used per token. |
| Skew | Some experts are picked far more often than others. On P1 the most used quarter covered 67% of picks and the most used half 91%. |
| Output matrix | The 615 MB matrix that turns the final list into a score per vocabulary entry. |
| Run | One pass through all 24 layers. |
| Batched run | A run carrying many known tokens at once (the prompt). |
| Generation run | A run carrying one token. |
| Time to first token (TTFT) | Load time plus prompt time. |
| Reasoning tokens | Hidden thinking the model writes before the answer, between the analysis and final markers. |
| Speculative decoding | A small model guesses several tokens; the big model checks them in one batched run. Output unchanged. Not tested here. |
| Memory-map | Telling Linux to treat a file as if it were memory. |
| Page | A 4 KB piece of a file or of memory. Linux loads and drops pages, not experts. |
| Page cache | Linux's in-RAM copy of file pages. |
| Read-ahead | Linux reading neighbouring pages on a guess. |
| Eviction | Dropping a page from RAM. Free for file pages. |
| Swap | Writing memory out to the SSD to make room. Not what happens to model pages. |
| Repack | llama.cpp's default private copy of expert weights in a rearranged layout. Switched off with `--no-repack`. |
| RAM cap | A cgroup limit on the server's RAM, used to make 20b behave like a model bigger than RAM. |
| Expert pool | Our own layer: fixed expert slots in the server's memory, direct SSD reads, own eviction rule. |
| LRU | "Least recently used": drop whatever was used longest ago. |
| Margin (cache-aware routing) | How far below the picked expert's score a stand-in already in RAM may be. 0 is normal routing. |
| Bad RAM | A small patch of memory cells that no longer hold their charge reliably, so a bit can come back flipped. Nothing reports it. |

**The margin rule in full** (25 Nov). After the router scores the experts, for each of the 4 picks:

1. Is less than half of this expert in RAM? If not, keep it.
2. If so, walk down the ranking (5th, 6th ...) for an expert that is at least 95% in RAM.
3. Take the first one whose score is within the margin of the pick it replaces. If none is that close, keep the original and read it from the SSD.

Measured: the gap between the 1st and 4th score is typically 0.68, and 1st to 32nd is 3.11. The 5th is within 0.5 of the 4th in 98% of cases, so 0.5 is a generous margin. At 0.5, 16% of picks were swapped.

## 8. Not verified

Things the thread explicitly left unchecked, or that do not add up.

- **`attn_sinks`.** A tensor of 64 numbers per layer, one per head. It is passed into the attention step. The description "an extra nothing candidate, so a head can put less than 100% on real tokens" is the assistant's understanding; how it is applied was not read.
- **Inside an expert.** "The two results are combined number by number" is a simplification. The source uses a specific combining function for gpt-oss that was not read in detail. What the 3 matrices of an expert each do is not explained in the thread's messages (one is named `ffn_up_exps`).
- **Key size against query size.** The thread gives key and value as 512 numbers per token per layer, and the query as 64 x 64 = 4,096. It also says each comparison uses lists of 64 numbers. How 512 numbers of key serve 64 heads was not explained.
- **Why the prompt splits into batches of 61, 11 and 4.** Seen in the trace, cause unchecked.
- **Token count for "What is your name".** 71 measured on 22 Nov; "72 tokens with the chat wrapping" was said the day before.
- **Expert MB per token.** 1,269 MB from the file map, about 1,270 in the profile, 1,211 MB on the expert chart. The difference was not explained.
- **What each layer "means".** "Low layers hold raw words, higher layers hold context" is an illustration, not measured.
- **Reasoning share of the full P1 response.** 2,068 tokens in total; how many were reasoning was not checked.
- **The "Reasoning: low" hint.** How to pass it to llama-server and how much it saves: untested.
- **Prompt cache reuse.** How much of the fixed chat wrapping llama-server reuses by default: unchecked.
- **Speculative decoding.** Whether a small model with the same tokeniser exists for gpt-oss, and whether it pays off here: unchecked.
- **Why model CPU time rises under the cap** (510 to 774 ms per token, and to about 1,620 ms with the pool). Threads spinning while one waits is a guess.
- **What Linux spends its 1,000-1,343 ms per token on.** Needs a profiler (`perf`, `bpftrace`), which needs sudo. Not approved yet.
- **RAM speed as the limit in RAM.** Supported by the time-by-step split matching bytes read. Not proven.
- **Source build against prebuilt.** 11.1 against 12.3 tokens/sec uncapped; how much is tracing and how much is the build was not separated.
- **Today's text against yesterday's.** Runs on different days give different text at temperature 0. The date in the prompt wrapping is the likely cause, not verified at the time.
- **Different answers with and without repack** at temperature 0. Explained as rounding from a different order of arithmetic; not tested further.
- **`W` and the exact `D`** used in the formal model: not stated in the thread.
