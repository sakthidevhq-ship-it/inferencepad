#!/usr/bin/env python3
"""Where the time went per generated token in a suite run: steps (from N lines) vs time outside the steps
(tracing checks, the routing check, sampling). Usage: tools/where.py <suite run dir e.g. prof/suite/cap4G-m0/p06> ..."""
import json, os, sys
for d in sys.argv[1:]:
    meta = dict(kv.split("=", 1) for kv in open(d + "/meta.txt").read().split(" prompt=")[0].split())
    t0, t1 = int(meta["req_start_ns"]), int(meta["req_end_ns"]); r = json.load(open(d + "/response-1.json"))
    tp = d + "/trace.tsv"
    if not os.path.exists(tp): tp = d + "/../trace.tsv"
    G = []; cur = None
    for l in open(tp):
        p = l.rstrip("\n").split("\t")
        if p[0] == "G":
            cur = {"s": int(p[3]), "exp": 0, "attn": 0, "out": 0, "oth": 0, "mb": 0.0} if t0 <= int(p[3]) <= t1 else None
            if cur: G.append(cur)
        elif cur is not None and p[0] == "N" and len(p) >= 10:
            w = p[5]; ns = int(p[6]); cur["mb"] += int(p[9]) / 2048
            k = "exp" if "_exps" in w else ("out" if w.startswith("output") else ("attn" if "attn_" in w else "oth"))
            cur[k] += ns
    n = r["timings"]["predicted_n"] - 1; g = G[-n:]
    wall = [(g[i + 1]["s"] - g[i]["s"]) / 1e6 for i in range(len(g) - 1)]
    m = lambda k: sum(x[k] for x in g[:-1]) / 1e6 / max(len(wall), 1)
    steps = m("exp") + m("attn") + m("out") + m("oth"); w = sum(wall) / max(len(wall), 1)
    print("%-28s margin %-4s | per token: wall %4.0f ms = experts %4.0f + attention %3.0f + output %3.0f + other steps %3.0f + OUTSIDE steps %4.0f | SSD %4.0f MB" % (
        d.replace("prof/suite/", ""), meta.get("margin", "0"), w, m("exp"), m("attn"), m("out"), m("oth"), w - steps, sum(x["mb"] for x in g[:-1]) / max(len(wall), 1)))
