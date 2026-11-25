#!/usr/bin/env python3
"""Turn the JSON from tools/summary.py into a plain HTML table (screenshot it for an image). Usage: tools/viewpng.py <summary.json> <out.html> [title]"""
import json, sys, html
d = json.load(open(sys.argv[1])); R = d["raw"]; title = sys.argv[3] if len(sys.argv) > 3 else "Current numbers"
head = ["In RAM" if r["cap"] != "4G" and r["margin"] == "0" else "%s cap, %s" % (r["cap"], "normal routing" if r["margin"] == "0" else "prefer experts in RAM (margin %s)" % r["margin"]) for r in R]
skip = {"RAM cap", "Routing margin", "Stalled on reads: at least one thread (% of time)", "Stalled on reads: every thread held up (% of time)"}
groups = {"Tokens/sec": "Speed", "CPU: share of the 6 threads' time computing": "Where the time goes", "SSD read per token (MB)": "Experts: RAM or SSD", "Picks swapped by routing": "Output"}
o = ['<meta charset="utf-8"><style>body{font:15px -apple-system,Helvetica,Arial,sans-serif;color:#1c1e21;background:#fff;margin:0;padding:28px 32px;width:980px}'
     'h2{margin:0 0 4px;font-size:21px}p{margin:0 0 16px;color:#5b616b}table{border-collapse:collapse;width:100%}th,td{padding:8px 12px;text-align:right;border-bottom:1px solid #e3e5e8}'
     'th{font-weight:600;vertical-align:bottom}td:first-child,th:first-child{text-align:left}tr.g td{background:#f3f5f8;font-weight:600;color:#3a4250;font-size:13px;text-align:left}'
     'tr.k td{font-size:19px;font-weight:650}td.sub{padding-left:28px;color:#5b616b}small{color:#7a808a}</style>',
     "<h2>%s</h2><p>%s</p><table><tr><th></th>%s</tr>" % (html.escape(title), html.escape(d.get("note", "")), "".join("<th>%s</th>" % html.escape(h) for h in head))]
for lab, vals in d["rows"]:
    if lab in skip: continue
    if lab in groups: o.append('<tr class="g"><td colspan="%d">%s</td></tr>' % (len(R) + 1, groups[lab]))
    sub = lab.startswith("  ")
    o.append('<tr%s><td%s>%s</td>%s</tr>' % (' class="k"' if lab == "Tokens/sec" else "", ' class="sub"' if sub else "", html.escape(lab.strip()),
             "".join("<td>%s</td>" % html.escape(v).replace(" (sampled)", "") for v in vals)))
o.append("</table><p style='margin-top:14px'><small>Generated tokens only. Expert counts are out of 96 picks per token (24 layers x 4), sampled from outside the server, so approximate. "
         "\"Inside Linux\" is CPU time the kernel spent bringing model pages in and pushing others out.</small></p>")
open(sys.argv[2], "w").write("\n".join(o))
