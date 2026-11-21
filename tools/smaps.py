#!/usr/bin/env python3
"""Biggest memory regions of a process: size, how much is in RAM, file-backed vs private. Usage: tools/smaps.py <pid> [n]"""
import re, sys
pid = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
regs = []; cur = None
for line in open(f"/proc/{pid}/smaps"):
    m = re.match(r"^([0-9a-f]+)-([0-9a-f]+) (\S+) \S+ \S+ \S+\s*(.*)$", line)
    if m:
        cur = {"perm": m[3], "name": m[4].split("/")[-1] or "[anon]", "kb": (int(m[2], 16) - int(m[1], 16)) // 1024}
        regs.append(cur)
    elif cur is not None:
        k, _, v = line.partition(":")
        if k in ("Rss", "Anonymous", "Private_Dirty", "Shared_Clean", "Private_Clean", "Swap"):
            cur[k] = int(v.split()[0])
print("%9s %9s %9s %9s %9s  %-5s %s" % ("size MB", "inRAM MB", "anon MB", "dirty MB", "swap MB", "perm", "what"))
for r in sorted(regs, key=lambda r: -r.get("Rss", 0))[:n]:
    print("%9.0f %9.0f %9.0f %9.0f %9.0f  %-5s %s" % (r["kb"] / 1024, r.get("Rss", 0) / 1024, r.get("Anonymous", 0) / 1024,
          r.get("Private_Dirty", 0) / 1024, r.get("Swap", 0) / 1024, r["perm"], r["name"]))
