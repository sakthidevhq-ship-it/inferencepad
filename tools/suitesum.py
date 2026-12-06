#!/usr/bin/env python3
"""One suite in numbers, and how its text compares with other suites.
Usage: tools/suitesum.py <suite dir> [<suite dir> ...]
First suite is the reference. Per prompt: generated tokens, tokens/sec, prompt seconds, finish reason, and for the
other suites whether answer and reasoning are identical to the reference. Last line per suite: totals."""
import glob, json, os, sys

def load(d):
    out = {}
    for f in sorted(glob.glob(os.path.join(d, "p*", "response-1.json"))):
        try:
            r = json.load(open(f))
        except ValueError:
            continue
        m = r["choices"][0]["message"]; t = r["timings"]
        out[f.split(os.sep)[-2]] = dict(n=t["predicted_n"], ms=t["predicted_ms"], pms=t["prompt_ms"], fin=r["choices"][0]["finish_reason"],
                                        text=(m.get("content") or "", m.get("reasoning_content") or ""))
    return out

suites = [(os.path.basename(d.rstrip("/")), load(d)) for d in sys.argv[1:]]
ref = suites[0][1]
for name, s in suites:
    if len(suites) > 1:
        print(name)
    same = cut = empty = 0
    for p, r in s.items():
        eq = p in ref and r["text"] == ref[p]["text"]
        same += eq; cut += r["fin"] != "stop"; empty += not r["text"][0].strip()
        if len(suites) > 1:
            print("  %s %4d tok %5.2f tok/s  prompt %5.1f s  %-6s %s" % (p, r["n"], 1000.0 * r["n"] / r["ms"], r["pms"] / 1000, r["fin"],
                                                                      "" if s is ref else ("same text" if eq else "TEXT DIFFERS")))
    n = sum(r["n"] for r in s.values()); ms = sum(r["ms"] for r in s.values())
    if not s:
        print("  no responses"); continue
    print("  %d prompts, %d tokens, %.2f tok/s, prompt %.1f s mean, %d cut off, %d empty answers%s" % (
        len(s), n, 1000.0 * n / ms, sum(r["pms"] for r in s.values()) / 1000 / len(s), cut, empty,
        "" if s is ref else ", %d of %d same text as %s" % (same, len(s), suites[0][0])))
