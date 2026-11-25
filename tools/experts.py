#!/usr/bin/env python3
"""Which experts each generated token used, and whether each weight was already in RAM when it was needed.
Needs a trace made with the residency patch (patches/apply_residency.py) via tools/suite.sh or tools/memcap.sh with OUT=...
What was in RAM comes from the exact B/A lines if the run had GGML_TRACE_RES=1 (slow), otherwise from the samples that
tools/ramwatch.py took from outside the server (ram.bin; approximate, up to ~0.2 s old, and no data for non-expert weights).
Usage: tools/experts.py <run dir>
Writes <run dir>/picks.tsv   one row per token x layer x picked expert
       <run dir>/weights.tsv one row per token x layer x other weight (attention, router, output)
       <run dir>/experts.json totals used for charts
State of a weight just before the step that needs it: full = all of it in RAM, none = nothing, partial = in between.
(first and last 4 KiB page of an expert are shared with its neighbours, so >=99% counts as full and <=1% as none)"""
import bisect, json, os, re, struct, sys
from collections import defaultdict, Counter

d = sys.argv[1]
meta_txt = open(os.path.join(d, "meta.txt")).read()
meta = dict(kv.split("=", 1) for kv in meta_txt.split(" prompt=")[0].split())
resp = json.load(open(os.path.join(d, "response-1.json")))
t0, t1 = int(meta["req_start_ns"]), int(meta["req_end_ns"])
PAGE_MB = 4096 / 1048576

graphs, cur = [], None
tpath = os.path.join(d, "trace.tsv")
if not os.path.exists(tpath): tpath = os.path.join(d, "..", "trace.tsv")      # suite runs share one trace
for line in open(tpath):
    p = line.rstrip("\n").split("\t")
    if p[0] == "G":
        cur = {"P": {}, "B": {}, "A": {}, "S": {}, "X": [], "M": {}, "PT": {}, "now": int(p[3])} if t0 <= int(p[3]) <= t1 else None
        if cur: graphs.append(cur)
    elif cur is not None and p[0] == "P" and len(p) >= 7:
        cur["P"][p[3]] = (int(p[4]), int(p[5]), [int(x) for x in p[6].split(",") if x]); cur["PT"][p[3]] = cur["now"]
    elif cur is not None and p[0] == "N" and len(p) >= 7:
        cur["now"] += int(p[6])                                   # estimated clock: run start + time of the steps so far
    elif cur is not None and p[0] == "M" and len(p) >= 6:              # expert pool: ids found in the pool, ids loaded
        cur["M"][p[2]] = (set(p[3].split(",")) - {""}, set(p[4].split(",")) - {""}, int(p[5]))
    elif cur is not None and p[0] == "S" and len(p) >= 7:
        cur["S"][int(p[3])] = (int(p[4]), int(p[5]), p[6])
    elif cur is not None and p[0] == "X" and len(p) >= 10:
        cur["X"].append((int(p[3]), int(p[4]), int(p[6]), int(p[7]), float(p[8]), float(p[9])))
    elif cur is not None and p[0] in "BA" and len(p) >= 7:
        cur[p[0]][(p[3], int(p[4]))] = (int(p[5]), int(p[6]))

n_gen = max(1, min(len(graphs) - 1, resp["timings"]["predicted_n"] - 1))
prompt, gen = graphs[:-n_gen], graphs[-n_gen:]

# samples from tools/ramwatch.py: (sweep start, sweep end, percent in RAM per layer x expert)
RAM = []; rpath = next((x for x in (os.path.join(d, "ram.bin"), os.path.join(d, "..", "ram.bin")) if os.path.exists(x)), None)
if rpath:
    raw = open(rpath, "rb").read(); REC = 16 + 24 * 32
    RAM = [struct.unpack_from("<qq", raw, i) + (raw[i + 16:i + REC],) for i in range(0, len(raw) - REC + 1, REC)]
RAM_T0 = [r[0] for r in RAM]; EXP_PAGES = 3231; stale_ms = []
def sampled(layer, e, when):
    """percent of this expert in RAM in the last sample of this layer taken before `when`, or None"""
    i = bisect.bisect_right(RAM_T0, when) - 1
    while i >= 0:
        a, b, v = RAM[i]; ts = a + (b - a) * (layer + 0.5) / 24
        if ts <= when: stale_ms.append((when - ts) / 1e6); return v[layer * 32 + e]
        i -= 1
    return None

def state(tot, inn):
    f = inn / tot if tot else 0
    return "full" if f >= 0.99 else ("none" if f <= 0.01 else "partial")

def split(name):
    m = re.match(r"blk\.(\d+)\.(.+)\.weight", name)
    return (int(m.group(1)), m.group(2)) if m else (-1, name.replace(".weight", ""))

EXP = ("ffn_gate_exps", "ffn_up_exps", "ffn_down_exps")
picks = open(os.path.join(d, "picks.tsv"), "w")
picks.write("token\tlayer\texpert\tstate\tin_ram_before_pct\tloaded_mb\tsize_mb\ttokens_since_last_pick\n")
wts = open(os.path.join(d, "weights.tsv"), "w")
wts.write("token\tlayer\tweight\tstate\tin_ram_before_pct\tloaded_mb\tsize_mb\n")

usage = [[0] * 32 for _ in range(24)]                 # picks per layer x expert
st_layer = [Counter() for _ in range(24)]              # full/partial/none per layer (expert picks)
st_mb = Counter(); need_mb = 0.0                       # MB needed, by state before
loaded_layer = [0.0] * 24
other = defaultdict(Counter); other_mb = defaultdict(lambda: [0.0, 0.0, 0.0])   # kind -> states ; [need, in before, loaded]
last = {}                                              # (layer, expert) -> token index of last pick
gap_stat = defaultdict(Counter)                        # gap bucket -> states
tok_summary = []; n_exact = n_sampled = n_unknown = 0
def bucket(g):
    if g is None: return "first time"
    for hi, lab in ((1, "1"), (2, "2"), (4, "3-4"), (8, "5-8"), (16, "9-16"), (32, "17-32"), (64, "33-64")):
        if g <= hi: return lab
    return "65+"

for t, g in enumerate(gen):
    ts = Counter(); t_need = t_in = t_load = 0.0
    for name, (n_ids, n_tok, ids) in g["P"].items():
        layer, kind = split(name)
        if kind != "ffn_gate_exps": continue
        for e in ids:
            tot = inn = aft = 0
            for k in EXP:
                b = g["B"].get(("blk.%d.%s.weight" % (layer, k), e)); a = g["A"].get(("blk.%d.%s.weight" % (layer, k), e))
                if b: tot += b[0]; inn += max(b[1], 0)
                if a and b: aft += max(a[1] - max(b[1], 0), 0)
            if not tot and g["M"]:                                    # the pool knows exactly: a slice was in a slot, or it was loaded
                ks = [g["M"].get("blk.%d.%s.weight" % (layer, k)) for k in EXP]; known = [x for x in ks if x]
                if known: tot = EXP_PAGES; inn = round(EXP_PAGES * sum(1 for x in known if str(e) in x[0]) / len(known)); aft = tot - inn
            if not tot:
                pct = sampled(layer, e, g["PT"].get(name, 0)) if RAM else None
                if pct is None: n_unknown += 1
                else: tot = EXP_PAGES; inn = round(EXP_PAGES * pct / 100); aft = tot - inn; n_sampled += 1
            else: n_exact += 1
            s = state(tot, inn); gp = (t - last[(layer, e)]) if (layer, e) in last else None
            last[(layer, e)] = t
            usage[layer][e] += 1; st_layer[layer][s] += 1; ts[s] += 1; gap_stat[bucket(gp)][s] += 1
            st_mb[s] += tot * PAGE_MB; need_mb += tot * PAGE_MB; loaded_layer[layer] += aft * PAGE_MB
            t_need += tot * PAGE_MB; t_in += inn * PAGE_MB; t_load += aft * PAGE_MB
            picks.write("%d\t%d\t%d\t%s\t%.0f\t%.2f\t%.2f\t%s\n" % (t + 1, layer + 1, e, s, 100 * inn / max(tot, 1), aft * PAGE_MB, tot * PAGE_MB, "" if gp is None else gp))
    for (name, e), (tot, inn) in g["B"].items():
        if e != -1: continue
        layer, kind = split(name)
        a = g["A"].get((name, e)); inn = max(inn, 0); ld = max(a[1] - inn, 0) if a else 0
        grp = "output" if kind == "output" else ("router" if kind == "ffn_gate_inp" else "attention")
        s = state(tot, inn); other[grp][s] += 1
        other_mb[grp][0] += tot * PAGE_MB; other_mb[grp][1] += inn * PAGE_MB; other_mb[grp][2] += ld * PAGE_MB
        wts.write("%d\t%s\t%s\t%s\t%.0f\t%.2f\t%.2f\n" % (t + 1, layer + 1 if layer >= 0 else "-", kind, s, 100 * inn / max(tot, 1), ld * PAGE_MB, tot * PAGE_MB))
    tok_summary.append([ts["full"], ts["partial"], ts["none"], round(t_need, 1), round(t_in, 1), round(t_load, 1)])
picks.close(); wts.close()
# all 32 router scores per generated token and layer (the last token of the run, which is the generated one)
n_swaps = 0; swap_gap = []
with open(os.path.join(d, "scores.tsv"), "w") as sc:
    sc.write("token\tlayer\tscores(32, by expert number)\n")
    for t, g in enumerate(gen):
        for layer in sorted(g["S"]):
            ne, nt, vals = g["S"][layer]; v = vals.split(",")
            sc.write("%d\t%d\t%s\n" % (t + 1, layer + 1, ",".join(v[(nt - 1) * ne:])))
        n_swaps += len(g["X"]); swap_gap += [x[4] - x[5] for x in g["X"]]

n = len(gen); tot_picks = sum(map(sum, usage))
out = {"meta": meta, "n_tokens": n, "usage": usage, "state_by_layer": [dict(c) for c in st_layer],
       "state_total": {k: sum(c[k] for c in st_layer) for k in ("full", "partial", "none")},
       "need_mb": need_mb, "need_mb_by_state": dict(st_mb), "loaded_mb_by_layer": loaded_layer,
       "other": {k: {"states": dict(v), "need_mb": other_mb[k][0], "in_before_mb": other_mb[k][1], "loaded_mb": other_mb[k][2]} for k, v in other.items()},
       "gap": {k: dict(v) for k, v in gap_stat.items()}, "tokens": tok_summary,
       "residency": {"exact": n_exact, "sampled": n_sampled, "unknown": n_unknown, "sample_age_ms_median": (sorted(stale_ms)[len(stale_ms) // 2] if stale_ms else None)},
       "swaps": n_swaps, "swap_gap_mean": (sum(swap_gap) / len(swap_gap) if swap_gap else 0), "prompt_batches": [next(iter(g["P"].values()))[1] if g["P"] else 0 for g in prompt]}
json.dump(out, open(os.path.join(d, "experts.json"), "w"))

pc = lambda a, b: 100.0 * a / max(b, 1e-9)
S = out["state_total"]
print("run: %s  cap=%s  %d generated tokens traced, %d expert picks (24 layers x 4 per token)" % (d, meta["cap"], n, tot_picks))
print("prompt batches (tokens per run):", out["prompt_batches"])
print("routing policy: margin=%s, %d of %d picks swapped for an expert already in RAM (%.1f%%), mean score given up %.2f" % (meta.get("margin", "0"), n_swaps, tot_picks, 100.0 * n_swaps / max(tot_picks, 1), out["swap_gap_mean"]))
print("what was in RAM: %d picks checked exactly inside the server, %d taken from outside samples (median age %s ms), %d unknown" % (
    n_exact, n_sampled, "%.0f" % out["residency"]["sample_age_ms_median"] if stale_ms else "-", n_unknown))
print("\nexperts, state in RAM just before use:  full %.1f%%   partial %.1f%%   none %.1f%%" % (pc(S["full"], tot_picks), pc(S["partial"], tot_picks), pc(S["none"], tot_picks)))
tin = sum(x[4] for x in tok_summary); tl = sum(x[5] for x in tok_summary)
print("expert bytes needed %.0f MB/token; already in RAM %.1f%%; pulled in during the step %.0f MB/token" % (need_mb / n, pc(tin, need_mb), tl / n))
print("\nother weights, state before use (count of token x tensor):")
for k in ("attention", "router", "output"):
    v = out["other"].get(k)
    if v: c = v["states"]; tt = sum(c.values()); print("  %-10s full %5.1f%%  partial %5.1f%%  none %5.1f%% | bytes already in RAM %5.1f%% | %.1f MB needed per token" % (
        k, pc(c.get("full", 0), tt), pc(c.get("partial", 0), tt), pc(c.get("none", 0), tt), pc(v["in_before_mb"], v["need_mb"]), v["need_mb"] / n))
print("\nper layer: distinct experts used | picks covered by the 4 / 8 / 16 most used | in RAM before: full / partial / none")
for l in range(24):
    u = sorted(usage[l], reverse=True); tt = sum(u); c = st_layer[l]
    print("  layer %2d   %2d of 32 | %3.0f%% / %3.0f%% / %3.0f%% | %3.0f%% / %3.0f%% / %3.0f%%" % (l + 1, sum(1 for x in u if x), pc(sum(u[:4]), tt), pc(sum(u[:8]), tt), pc(sum(u[:16]), tt),
          pc(c["full"], tt), pc(c["partial"], tt), pc(c["none"], tt)))
allu = sorted((x for row in usage for x in row), reverse=True)
print("\nall 768 experts: %d never picked; most used quarter (192) covers %.0f%% of picks; half (384) covers %.0f%%" % (sum(1 for x in allu if x == 0), pc(sum(allu[:192]), tot_picks), pc(sum(allu[:384]), tot_picks)))
print("\nin RAM before use, by how many tokens ago this layer last picked the same expert:")
for lab in ("1", "2", "3-4", "5-8", "9-16", "17-32", "33-64", "65+", "first time"):
    c = gap_stat.get(lab)
    if c: tt = sum(c.values()); print("  %-10s %6d picks (%4.1f%%) | full %5.1f%%  partial %5.1f%%  none %5.1f%%" % (lab, tt, pc(tt, tot_picks), pc(c["full"], tt), pc(c["partial"], tt), pc(c["none"], tt)))
