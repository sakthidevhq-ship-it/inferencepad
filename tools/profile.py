#!/usr/bin/env python3
"""Turn a per-step trace (from tools/memcap.sh with OUT=...) into a profile: per token, per layer, per step,
with SSD reads. Optionally compares against a baseline run where everything was in RAM.
Usage: tools/profile.py <run dir> [baseline dir]      writes <run dir>/summary.json and prints a report"""
import json, os, re, statistics, sys
from collections import defaultdict

KINDS = ["attention", "router", "experts", "output", "other"]

def load(d):
    meta = dict(kv.split("=", 1) for kv in open(os.path.join(d, "meta.txt")).read().split(" prompt=")[0].split())
    meta["prompt"] = open(os.path.join(d, "meta.txt")).read().split(" prompt=")[1].strip()
    resp = json.load(open(os.path.join(d, "response-1.json")))
    t0, t1 = int(meta["req_start_ns"]), int(meta["req_end_ns"])
    graphs, cur = [], None
    for line in open(os.path.join(d, "trace.tsv")):
        p = line.rstrip("\n").split("\t")
        if p[0] == "G":
            cur = {"start": int(p[3]), "nodes": []}
            if t0 <= cur["start"] <= t1: graphs.append(cur)
            else: cur = None
        elif cur is not None and len(p) >= 10:
            cur["nodes"].append((int(p[2]), p[3], p[4], p[5], int(p[6]), int(p[7]), int(p[9])))
    return meta, resp, graphs

def classify(nodes):
    """yield (layer, kind, weight, ns, majflt, mb) per node; layer -1 = before/after the 24 layers"""
    layer, phase = -1, "other"
    for node_n, op, name, w, ns, maj, inblock in nodes:
        m = re.match(r"blk\.(\d+)\.", w) or re.search(r"-(\d+)$", name)
        if m: layer = int(m.group(1))
        if name.startswith("attn_norm"): phase = "attention"
        elif name.startswith(("ffn_inp", "attn_post_norm")): phase = "experts"
        elif name.startswith("result") or w.startswith("output"): phase, layer = "output", -1
        kind = phase
        if phase == "experts":
            kind = "experts" if "_exps" in w else ("router" if ("ffn_gate_inp" in w or "exps" not in w) else "experts")
        if "attn_" in w and "norm" not in w: kind = "attention"
        yield layer, kind, w, ns, maj, inblock / 2048.0

def summarise(graph):
    g = {"ms": 0.0, "mb": 0.0, "faults": 0, "kind_ms": defaultdict(float), "kind_mb": defaultdict(float),
         "layer_ms": [[0.0] * len(KINDS) for _ in range(24)], "layer_mb": [0.0] * 24, "w_mb": defaultdict(float)}
    for layer, kind, w, ns, maj, mb in classify(graph["nodes"]):
        ms = ns / 1e6
        g["ms"] += ms; g["mb"] += mb; g["faults"] += maj
        g["kind_ms"][kind] += ms; g["kind_mb"][kind] += mb
        if 0 <= layer < 24:
            g["layer_ms"][layer][KINDS.index(kind)] += ms; g["layer_mb"][layer] += mb
        if mb > 0 and w != "-": g["w_mb"][w] += mb
    return g

def analyse(d):
    meta, resp, graphs = load(d)
    tm = resp["timings"]
    n_gen = max(1, min(len(graphs) - 1, tm["predicted_n"] - 1))
    S = [summarise(g) for g in graphs]
    for i, g in enumerate(graphs):
        S[i]["start_s"] = (g["start"] - graphs[0]["start"]) / 1e9
    return meta, resp, S[:-n_gen], S[-n_gen:]

def med(xs): return statistics.median(xs) if xs else 0.0

run = sys.argv[1]
meta, resp, P, G = analyse(run)
base = None
if len(sys.argv) > 2:
    bmeta, bresp, BP, BG = analyse(sys.argv[2])
    base = {"meta": bmeta, "resp": bresp, "P": BP, "G": BG}
tm = resp["timings"]
msg = resp["choices"][0]["message"]

def agg(S):
    return {"n": len(S), "ms": sum(g["ms"] for g in S), "mb": sum(g["mb"] for g in S), "faults": sum(g["faults"] for g in S),
            "kind_ms": {k: sum(g["kind_ms"][k] for g in S) for k in KINDS},
            "kind_mb": {k: sum(g["kind_mb"][k] for g in S) for k in KINDS},
            "layer_ms": [[sum(g["layer_ms"][l][j] for g in S) for j in range(len(KINDS))] for l in range(24)],
            "layer_mb": [sum(g["layer_mb"][l] for g in S) for l in range(24)]}

out = {
    "meta": meta, "kinds": KINDS,
    "timings": {k: tm[k] for k in ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms", "predicted_per_second", "prompt_per_second")},
    "answer_chars": len(msg.get("content") or ""), "reasoning_chars": len(msg.get("reasoning_content") or ""),
    "finish": resp["choices"][0].get("finish_reason"),
    "prompt": {"graphs": [{"ms": g["ms"], "mb": g["mb"], "start_s": g["start_s"]} for g in P], **agg(P)},
    "gen": agg(G),
    "tokens": [{"start_s": round(g["start_s"], 3), "ms": round(g["ms"], 2), "mb": round(g["mb"], 2), "faults": g["faults"],
                "kind_ms": [round(g["kind_ms"][k], 2) for k in KINDS], "kind_mb": [round(g["kind_mb"][k], 2) for k in KINDS],
                "layer_mb": [round(x, 2) for x in g["layer_mb"]], "layer_ms": [round(sum(x), 2) for x in g["layer_ms"]]} for g in G],
}
w = defaultdict(float)
for g in G:
    for k, v in g["w_mb"].items(): w[k] += v
out["weights_read"] = sorted(([k, round(v, 1)] for k, v in w.items()), key=lambda x: -x[1])[:400]
if base:
    out["base"] = {"meta": base["meta"], "timings": {k: base["resp"]["timings"][k] for k in out["timings"]},
                   "gen": agg(base["G"]), "prompt": agg(base["P"]),
                   "token_ms_median": med([g["ms"] for g in base["G"]]),
                   "same_output": (base["resp"]["choices"][0]["message"].get("content") == msg.get("content"))}
json.dump(out, open(os.path.join(run, "summary.json"), "w"))

# ---- text report ----
def line(label, a): print("  %-12s %9.1f s   %8.0f MB from SSD   %7d faults" % (label, a["ms"] / 1000, a["mb"], a["faults"]))
print("run: %s   cap=%s   prompt: %s" % (run, meta["cap"], meta["prompt"]))
print("server says: prompt %d tok in %.2f s | generated %d tok in %.1f s (%.2f tok/s) | finish=%s" % (
    tm["prompt_n"], tm["prompt_ms"] / 1000, tm["predicted_n"], tm["predicted_ms"] / 1000, tm["predicted_per_second"], out["finish"]))
print("traced:      %d prompt graphs, %d generation graphs" % (len(P), len(G)))
line("prompt", out["prompt"]); line("generation", out["gen"])
print("generation by step:")
for k in KINDS:
    b = (" | in-RAM run: %7.1f s" % (out["base"]["gen"]["kind_ms"][k] / 1000)) if base else ""
    print("  %-10s %8.1f s  %5.1f%%   %8.0f MB from SSD%s" % (k, out["gen"]["kind_ms"][k] / 1000,
          100 * out["gen"]["kind_ms"][k] / max(out["gen"]["ms"], 1e-9), out["gen"]["kind_mb"][k], b))
ms = [t["ms"] for t in out["tokens"]]; mb = [t["mb"] for t in out["tokens"]]
print("per generated token: median %.0f ms, min %.0f, max %.0f | SSD read median %.0f MB, min %.0f, max %.0f" % (
    med(ms), min(ms), max(ms), med(mb), min(mb), max(mb)))
if base: print("in-RAM run per token: median %.0f ms | same answer text: %s" % (out["base"]["token_ms_median"], out["base"]["same_output"]))
print("per layer, average per generated token (ms: attention / router / experts | MB from SSD):")
n = len(G)
for l in range(24):
    a = out["gen"]["layer_ms"][l]
    print("  layer %2d  %6.1f / %4.1f / %6.1f ms | %6.1f MB" % (l + 1, a[0] / n, a[1] / n, a[2] / n, out["gen"]["layer_mb"][l] / n))
print("most re-read tensors during generation (MB read in total; each expert tensor is 141 MB):")
for k, v in out["weights_read"][:8]: print("  %-32s %8.0f MB" % (k, v))
