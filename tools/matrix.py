#!/usr/bin/env python3
"""Compare whole suites prompt by prompt, using the numbers of tools/summary.py.
Usage: tools/matrix.py <baseline suite dir> <suite dir> ... [--json out.json] [--answers out.md]
For each prompt: tokens/sec, output tokens, CPU time per token inside Linux, SSD MB per token, experts fully in RAM, swapped %, answer vs baseline."""
import importlib.util, io, json, os, sys, contextlib
a = sys.argv[1:]
def opt(k):
    if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
jout, aout = opt("--json"), opt("--answers")
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "summary.py")).read().split("\nR = [load(d)")[0].replace("a = sys.argv[1:]", "a = []")
ns = {}; exec(compile(src, "summary.py", "exec"), ns); load = ns["load"]
suites = [s.rstrip("/") for s in a]; prompts = sorted(p for p in os.listdir(suites[0]) if p.startswith("p"))
D = {s: {p: load(s + "/" + p) for p in prompts if os.path.exists(s + "/" + p + "/experts.json")} for s in suites}
ptxt = {p: open(suites[0] + "/" + p + "/meta.txt").read().split(" prompt=")[1].strip() for p in prompts}
short = lambda s: os.path.basename(s)
lf = os.path.join(here, "..", "prompts", "set1.labels")
LAB = dict(zip(prompts_all := ["p%02d" % (i + 1) for i in range(99)], [l.strip() for l in open(lf)])) if os.path.exists(lf) else {}
print("prompt | " + " | ".join("%s: tok/s, tokens, Linux CPU ms/tok, SSD MB/tok, full of 96, swapped" % short(s) for s in suites) + " | answer vs baseline")
for p in prompts:
    cells = []; ans = []
    for s in suites:
        r = D[s].get(p)
        if not r: cells.append("missing"); continue
        cells.append("%.2f, %d%s, %s, %.0f, %.0f, %.0f%%" % (r["tok_s"], r["tokens"], "" if r["finish"] == "stop" else "+", "%.0f" % r["sys_ms"] if "sys_ms" in r else "-", r["ssd_mb"], r["full"], r["swapped"]))
        if s != suites[0]: ans.append("same" if r["text"] == D[suites[0]][p]["text"] else "differs")
    print("%s | %s | %s" % (LAB.get(p, p), " | ".join(cells), " / ".join(ans)))
print()
for s in suites:
    R = list(D[s].values()); tok = sum(r["tokens"] for r in R); sec = sum(r["gen_s"] for r in R)
    w = lambda k: sum(r.get(k, 0) * r["tokens"] for r in R) / max(tok, 1)
    print("%-14s all prompts: %5d tokens in %6.0f s = %.2f tok/s | per token: CPU in model %.0f ms, in Linux %.0f ms, threads busy %.0f%%, SSD stall %.0f%%, SSD %.0f MB, fully in RAM %.0f of 96, swapped %.1f%%" % (
        short(s), tok, sec, tok / max(sec, 1e-9), w("user_ms"), w("sys_ms"), w("cpu_share"), w("io_full"), w("ssd_mb"), w("full"), w("swapped")))
if jout: json.dump({"prompts": ptxt, "suites": {short(s): {p: {k: v for k, v in r.items()} for p, r in D[s].items()} for s in suites}}, open(jout, "w"), indent=1)
if aout:
    with open(aout, "w") as f:
        for p in prompts:
            f.write("## %s: %s\n\n" % (p, ptxt[p]))
            for s in suites:
                r = D[s].get(p)
                if r: f.write("### %s (%d tokens, %s)\n\n%s\n\n" % (short(s), r["tokens"], r["finish"], r["text"]))
