#!/usr/bin/env python3
"""One table of the main numbers for a set of suite runs (one prompt each), runs as columns.
Usage: tools/summary.py <baseline run dir, e.g. prof/suite/view-ram/p06> <run dir> ... [--json out.json]
Generation numbers cover the generated tokens only (from the first generation run to the last), not the prompt."""
import bisect, json, os, sys
a = sys.argv[1:]; jout = a[a.index("--json") + 1] if "--json" in a else None
dirs = [x for i, x in enumerate(a) if x != "--json" and (i == 0 or a[i - 1] != "--json")]
THREADS = 6
def load(d):
    meta = dict(kv.split("=", 1) for kv in open(d + "/meta.txt").read().split(" prompt=")[0].split())
    r = json.load(open(d + "/response-1.json")); t = r["timings"]; ex = json.load(open(d + "/experts.json"))
    t0, t1 = int(meta["req_start_ns"]), int(meta["req_end_ns"])
    tp = d + "/trace.tsv" if os.path.exists(d + "/trace.tsv") else d + "/../trace.tsv"
    G = []; cur = None
    for l in open(tp):
        p = l.split("\t", 10)
        if p[0] == "G":
            cur = {"s": int(p[3]), "exp": 0, "mb": 0.0} if t0 <= int(p[3]) <= t1 else None
            if cur: G.append(cur)
        elif cur is not None and p[0] == "N" and len(p) >= 10:
            cur["mb"] += int(p[9]) / 2048
            if "_exps" in p[5]: cur["exp"] += int(p[6])
    g = G[-(t["predicted_n"] - 1):]; n = len(g) - 1; w0, w1 = g[0]["s"], g[-1]["s"]; wall = (w1 - w0) / 1e6
    o = {"name": d.replace("prof/suite/", ""), "cap": meta["cap"], "margin": meta.get("margin", "0"), "pool": meta.get("pool", "0"), "cpus": meta.get("cpus", "all"), "threads": int(meta.get("threads", 6)),
         "tok_s": t["predicted_per_second"], "tokens": t["predicted_n"], "load_s": float(meta["load_s"]), "prompt_s": t["prompt_ms"] / 1000,
         "gen_s": t["predicted_ms"] / 1000, "ms_tok": wall / n, "exp_ms": sum(x["exp"] for x in g[:-1]) / 1e6 / n,
         "ssd_mb": sum(x["mb"] for x in g[:-1]) / n, "text": r["choices"][0]["message"].get("content") or "", "finish": r["choices"][0]["finish_reason"]}
    S = ex["state_total"]; nt = ex["n_tokens"]; picks = sum(S.values())
    o.update(full=S["full"] / nt, partial=S["partial"] / nt, none=S["none"] / nt, swapped=100.0 * ex.get("swaps", 0) / max(picks, 1),
             in_ram_pct=100.0 * sum(x[4] for x in ex["tokens"]) / max(ex["need_mb"], 1e-9), exact=ex.get("residency", {}).get("exact", 0) > 0)
    cp = d + "/../cg.tsv"
    if os.path.exists(cp):
        rows = [[int(x) for x in l.split("\t")] for l in open(cp) if l.count("\t") >= 5]; ts = [x[0] for x in rows]
        at = lambda when: rows[min(max(bisect.bisect_left(ts, when), 0), len(rows) - 1)]
        x, y = at(w0), at(w1); span = (y[0] - x[0]) / 1e3; d_ = [(y[i] - x[i]) for i in range(1, 6)]          # all in us
        if len(x) >= 10: o.update(anon_mb=y[8] / 1048576, file_mb=y[9] / 1048576)
        if len(x) >= 8: o.update(user_ms=(y[6] - x[6]) / 1e3 / n, sys_ms=(y[7] - x[7]) / 1e3 / n)
        o.update(cpu_share=100.0 * d_[0] / (span * o["threads"]), cpu_ms=d_[0] / 1e3 / n, mem_some=100.0 * d_[1] / span, mem_full=100.0 * d_[2] / span,
                 io_some=100.0 * d_[3] / span, io_full=100.0 * d_[4] / span)
    return o
R = [load(d) for d in dirs]; base = R[0]
for r in R: r["answer"] = "baseline" if r is base else ("same text" if r["text"] == base["text"] else "different text")
f = lambda k, fmt: [(fmt % r[k]) if k in r else "not measured" for r in R]
rows = [("RAM cap", [r["cap"] for r in R]), ("CPUs / threads", ["%s / %d" % (r["cpus"], r["threads"]) for r in R]), ("Routing margin", [r["margin"] for r in R]), ("Expert pool (MB)", [r["pool"] for r in R]),
        ("RAM at the end: own memory / file cache (MB)", ["%.0f / %.0f" % (r["anon_mb"], r["file_mb"]) if "anon_mb" in r else "not measured" for r in R]),
        ("Tokens/sec", f("tok_s", "%.2f")), ("Output tokens", f("tokens", "%d")),
        ("Load / prompt / generation (s)", ["%.0f / %.1f / %.1f" % (r["load_s"], r["prompt_s"], r["gen_s"]) for r in R]),
        ("Time per token (ms)", f("ms_tok", "%.0f")), ("  of which expert steps (ms)", f("exp_ms", "%.0f")),
        ("CPU: share of the threads' time computing", f("cpu_share", "%.0f%%")), ("CPU time per token (ms, all threads)", f("cpu_ms", "%.0f")),
        ("  in the model's code / inside Linux (ms)", ["%.0f / %.0f" % (r["user_ms"], r["sys_ms"]) if "user_ms" in r else "not measured" for r in R]),
        ("Memory stall / SSD stall, every thread (% of time)", ["%.0f%% / %.0f%%" % (r["mem_full"], r["io_full"]) if "io_full" in r else "not measured" for r in R]),
        ("Stalled on reads: every thread held up (% of time)", ["%.0f%%" % max(r["mem_full"], r["io_full"]) if "io_full" in r else "not measured" for r in R]),
        ("Stalled on reads: at least one thread (% of time)", ["%.0f%%" % max(r["mem_some"], r["io_some"]) if "io_some" in r else "not measured" for r in R]),
        ("SSD read per token (MB)", f("ssd_mb", "%.0f")),
        ("Experts per token: fully in RAM / partly / not at all", ["%.0f / %.0f / %.0f%s" % (r["full"], r["partial"], r["none"], "" if r["exact"] else " (sampled)") for r in R]),
        ("Expert bytes already in RAM", f("in_ram_pct", "%.0f%%")), ("Picks swapped by routing", f("swapped", "%.1f%%")),
        ("Answer vs baseline", [r["answer"] + ("" if r["finish"] == "stop" else ", cut off") for r in R])]
print("| | " + " | ".join(r["name"] for r in R) + " |"); print("|---" * (len(R) + 1) + "|")
for lab, v in rows: print("| %s | %s |" % (lab, " | ".join(v)))
if jout: json.dump({"runs": [r["name"] for r in R], "rows": rows, "raw": R}, open(jout, "w"), indent=1)
