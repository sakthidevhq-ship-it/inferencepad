import json, sys
d = json.load(open(sys.argv[1])); n = d["n_tokens"]; U = d["usage"]
C = {"full": "#1f5fbf", "partial": "#8fb8ee", "none": "#c9ccd1"}
o = []
W = 728
# ---- heatmap
x0, y0, cw, ch = 62, 30, 20, 13
mx = max(map(max, U))
o.append('<h3>How often each expert was picked (699 generated tokens)</h3><p>Rows are layers, columns are the 32 experts of that layer. Darker = picked for more tokens. White = never picked.</p>')
o.append('<svg viewBox="0 0 %d %d">' % (W, y0 + 24 * ch + 34))
for e in range(32):
    if e % 4 == 0 or e == 31: o.append('<text class="m" x="%d" y="%d" text-anchor="middle">%d</text>' % (x0 + e * cw + cw / 2, y0 - 6, e))
o.append('<text class="m" x="%d" y="12">expert number</text>' % x0)
for l in range(24):
    o.append('<text class="m" x="%d" y="%d" text-anchor="end">layer %d</text>' % (x0 - 6, y0 + l * ch + 10, l + 1))
    for e in range(32):
        v = U[l][e]
        f = (v / mx) ** 0.6
        fill = "var(--card)" if v == 0 else "rgba(31,95,191,%.3f)" % (0.08 + 0.92 * f)
        o.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s" stroke="var(--border)" stroke-width="0.5"/>' % (x0 + e * cw, y0 + l * ch, cw - 1, ch - 1, fill))
ly = y0 + 24 * ch + 14
for i, (lab, v) in enumerate((("never", 0), ("%d tokens" % (mx // 8), mx // 8), ("%d" % (mx // 2), mx // 2), ("%d (most)" % mx, mx))):
    f = (v / mx) ** 0.6; fill = "var(--card)" if v == 0 else "rgba(31,95,191,%.3f)" % (0.08 + 0.92 * f)
    o.append('<rect x="%d" y="%d" width="16" height="11" fill="%s" stroke="var(--border)" stroke-width="0.5"/><text class="m" x="%d" y="%d">%s</text>' % (x0 + i * 130, ly, fill, x0 + i * 130 + 22, ly + 10, lab))
o.append('</svg>')
# ---- legend
leg = '<div class="leg">' + "".join('<span><i style="background:%s"></i>%s</span>' % (C[k], t) for k, t in (("full", "all of it in RAM"), ("partial", "part of it in RAM"), ("none", "none of it in RAM"))) + '</div>'
def bars(title, sub, rows):
    o.append('<h3>%s</h3><p>%s</p>%s' % (title, sub, leg))
    h = 20; lx = 150; bw = W - lx - 150
    o.append('<svg viewBox="0 0 %d %d">' % (W, len(rows) * h + 6))
    for i, (lab, c, note) in enumerate(rows):
        y = i * h + 3; tt = sum(c.get(k, 0) for k in C) or 1; x = lx
        o.append('<text x="%d" y="%d" text-anchor="end">%s</text>' % (lx - 8, y + 12, lab))
        for k in ("full", "partial", "none"):
            w = bw * c.get(k, 0) / tt
            if w > 0.5:
                o.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="2" fill="%s"/>' % (x, y, max(w - 2, 0.5), h - 5, C[k]))
                if w > 34: o.append('<text class="in%s" x="%.1f" y="%d" text-anchor="middle">%.0f%%</text>' % ("" if k == "full" else " dk", x + w / 2 - 1, y + 11.5, 100 * c.get(k, 0) / tt))
            x += w
        o.append('<text class="m" x="%d" y="%d">%s</text>' % (lx + bw + 8, y + 12, note))
    o.append('</svg>')
tot = sum(sum(v.values()) for v in d["gap"].values())
G = [("previous token", "1"), ("2 tokens ago", "2"), ("3-4 tokens ago", "3-4"), ("5-8 tokens ago", "5-8"), ("9-16 tokens ago", "9-16"), ("17-32 tokens ago", "17-32"), ("33+ tokens ago", None), ("never before", "first time")]
rows = []
for lab, k in G:
    c = d["gap"].get(k, {}) if k else {s: d["gap"].get("33-64", {}).get(s, 0) + d["gap"].get("65+", {}).get(s, 0) for s in C}
    rows.append((lab, c, "%.0f%% of picks" % (100 * sum(c.values()) / tot)))
bars("Was the expert in RAM when it was needed? By when that layer last used it", "4 GB cap. Each bar is all picks where the same expert was last picked that long ago.", rows)
other = d["other"]
rows = [("Experts", d["state_total"], "1,211 MB per token")]
for k, lab in (("attention", "Attention weights"), ("router", "Routers"), ("output", "Output matrix")):
    rows.append((lab, other[k]["states"], "%.0f MB per token" % (other[k]["need_mb"] / n)))
bars("Same question for each kind of weight", "4 GB cap, state just before the step that uses the weight.", rows)
css = """*{box-sizing:border-box}body{font-family:var(--font-sans,system-ui);font-size:13px;color:var(--foreground,#111);margin:0;padding:4px 2px}
h3{font-size:14px;margin:18px 0 2px}h3:first-child{margin-top:0}p{margin:0 0 8px;color:var(--muted-foreground,#666);font-size:12px}
svg{width:100%;height:auto;display:block}text{fill:var(--foreground,#111);font-size:11.5px}.m{fill:var(--muted-foreground,#666);font-size:10.5px}
.in{fill:#fff;font-size:10.5px;font-weight:600}.in.dk{fill:#16253d}
.leg{display:flex;gap:16px;font-size:11.5px;color:var(--muted-foreground,#666);margin:0 0 6px}.leg i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:5px;vertical-align:-1px}"""
open(sys.argv[2], "w").write('<!doctype html><html><head><meta charset="utf-8"><title>Expert picks at 4 GB</title><style>%s</style></head><body>%s</body></html>' % (css, "\n".join(o)))
