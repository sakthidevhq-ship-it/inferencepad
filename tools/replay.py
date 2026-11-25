#!/usr/bin/env python3
"""Replay a recorded expert-pick trace through different RAM cache policies and estimate tokens/sec.
Usage: tools/replay.py <run dir with picks.tsv> [slots]     one slot = one whole expert (13.2 MB)
Model: token time = base_ms + missed_MB * ms_per_mb. Whole experts only (Linux really works in 4 KiB pages)."""
import sys, collections, math
d = sys.argv[1]; SLOTS = int(sys.argv[2]) if len(sys.argv) > 2 else 216
MB = 13.2; BASE = 101.0; MS_PER_MB = 1.45
toks = collections.defaultdict(list); real = collections.defaultdict(float)
for i, l in enumerate(open(d + "/picks.tsv")):
    if i == 0: continue
    p = l.split("\t"); toks[int(p[0])].append((int(p[1]), int(p[2]))); real[int(p[0])] += float(p[5])
T = [toks[t] for t in sorted(toks)]
n = len(T); allp = [k for t in T for k in t]
freq = collections.Counter(allp)
half = collections.Counter(k for t in T[:n // 2] for k in t)

def run(policy, pinned=(), start=0):
    pinned = set(pinned); cap = SLOTS - len(pinned); cache = {}; miss = 0; cnt = 0
    crf = collections.defaultdict(float); seen_at = {}
    if policy == "belady":
        pos = collections.defaultdict(list)
        for ti, t in enumerate(T):
            for k in t: pos[k].append(ti)
        ptr = collections.Counter()
    def score(x, ti): return crf[x] * 0.5 ** ((ti - seen_at[x]) / 128.0)
    for ti, t in enumerate(T):
        cur = set(t)
        for k in t:
            if k in seen_at: crf[k] = score(k, ti)
            crf[k] += 1; seen_at[k] = ti
            hit = k in pinned or k in cache
            if ti >= start: cnt += 1; miss += 0 if hit else 1
            if policy == "belady": ptr[k] += 1
            if k in pinned or cap <= 0: continue
            if not hit and len(cache) >= cap:
                cand = [x for x in cache if x not in cur] or list(cache)
                if policy == "lru": v = min(cand, key=lambda x: cache[x])
                elif policy == "crf": v = min(cand, key=lambda x: (int(math.log2(max(score(x, ti), 1e-9))), cache[x]))
                else: v = max(cand, key=lambda x: pos[x][ptr[x]] if ptr[x] < len(pos[x]) else 10 ** 9)
                del cache[v]
            cache[k] = ti
    return miss / max(cnt, 1), miss * MB / (n - start)

def show(name, r):
    mr, mb = r; ms = BASE + mb * MS_PER_MB
    print("  %-58s %5.1f%% missed  %5.0f MB/token  ~%4.0f ms  ~%.2f tok/s" % (name, 100 * mr, mb, ms, 1000 / ms))

print("%d tokens, %d picks, %d slots = %.0f MB for experts" % (n, len(allp), SLOTS, SLOTS * MB))
r = sum(real.values()) / n
print("  %-58s %14s %5.0f MB/token  ~%4.0f ms  ~%.2f tok/s   (measured: 763 ms, 1.31 tok/s)" % ("MEASURED: what Linux did (4 KiB pages)", "", r, BASE + r * MS_PER_MB, 1000 / (BASE + r * MS_PER_MB)))
show("LRU on whole experts (keep most recently used)", run("lru"))
show("recency + frequency (llama.cpp GPU cache rule)", run("crf"))
top = [k for k, _ in freq.most_common(SLOTS)]
show("pin the most used, ranked on this same run (hindsight)", run("none", top))
for share in (0.5, 0.75):
    k = int(SLOTS * share); show("pin top %d (hindsight) + LRU on the other %d slots" % (k, SLOTS - k), run("lru", [x for x, _ in freq.most_common(k)]))
print(" second half of the run only, ranking learned on the first half (no hindsight):")
h = n // 2
show("LRU on whole experts", run("lru", (), h))
show("pin the most used of the first half", run("none", [k for k, _ in half.most_common(SLOTS)], h))
k = SLOTS // 2; show("pin top %d of first half + LRU on the rest" % k, run("lru", [x for x, _ in half.most_common(k)], h))
show("recency + frequency", run("crf", (), h))
print(" best possible with whole-expert swaps (knows the future):")
show("Belady optimal", run("belady"))
