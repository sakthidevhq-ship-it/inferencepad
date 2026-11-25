#!/usr/bin/env python3
"""How well does a run with stand-in experts predict the experts the exact run wants?
Usage: tools/agree.py <exact suite dir> <routed suite dir>
For each prompt, takes the generated tokens up to where the two outputs part ways (layer 1 wants the same experts in both
runs = same tokens so far) and compares, layer by layer, the 4 experts the router WANTED in the routed run (before any swap)
with the 4 the exact run used. Earlier swaps in the routed run disturb the later layers; this measures by how much."""
import os, sys
from collections import defaultdict
A, B = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
def want(path):
    W = defaultdict(dict)
    for i, l in enumerate(open(path)):
        if i == 0: continue
        t, layer, sc = l.rstrip("\n").split("\t"); v = [float(x) for x in sc.split(",")]
        W[int(t)][int(layer)] = frozenset(sorted(range(len(v)), key=lambda e: -v[e])[:4])
    return W
def swaps(d):                 # (token, layer) pairs that had a swap in the routed run, from picks vs wanted
    return None
tot = hit = 0; by_layer = defaultdict(lambda: [0, 0]); by_tok = defaultdict(lambda: [0, 0]); allsame = [0, 0]
print("prompt | tokens compared (same text so far) of exact run | wanted experts that match the exact run")
for p in sorted(os.listdir(A)):
    fa, fb = A + "/" + p + "/scores.tsv", B + "/" + p + "/scores.tsv"
    if not (os.path.exists(fa) and os.path.exists(fb)): continue
    a, b = want(fa), want(fb); n = 0; h = c = 0
    for t in sorted(a):
        if t not in b or a[t].get(1) != b[t].get(1): break
        n += 1; same = True
        for layer in range(2, 25):
            if layer not in a[t] or layer not in b[t]: continue
            k = len(a[t][layer] & b[t][layer]); h += k; c += 4; by_layer[layer][0] += k; by_layer[layer][1] += 4
            by_tok[min(t, 50) // 10][0] += k; by_tok[min(t, 50) // 10][1] += 4; same &= (k == 4)
        allsame[0] += same; allsame[1] += 1
    tot += c; hit += h
    print("%s | %d of %d | %.1f%%" % (p, n, len(a), 100.0 * h / max(c, 1)))
print("\nall prompts: %.1f%% of wanted experts match (%d of %d); tokens where every layer matched: %d of %d" % (100.0 * hit / max(tot, 1), hit, tot, allsame[0], allsame[1]))
print("by layer:", "  ".join("%d:%.0f%%" % (l, 100.0 * v[0] / v[1]) for l, v in sorted(by_layer.items())))
print("by token position:", "  ".join("%s:%.0f%%" % ("%d-%d" % (k * 10, k * 10 + 9) if k < 5 else "50+", 100.0 * v[0] / v[1]) for k, v in sorted(by_tok.items())))
