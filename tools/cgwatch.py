#!/usr/bin/env python3
"""Sample the Linux counters of the server's capped group from outside, 10 times a second.
Usage: tools/cgwatch.py <cgroup dir> <out.tsv>
Columns: monotonic ns | CPU time used (us) | memory stall some / full (us) | I/O stall some / full (us) | CPU time in the program / in Linux (us) | bytes of own memory / of file cache
"some" = at least one thread was held up; "full" = every runnable thread was held up at once (nothing computing)."""
import sys, time
cg, out = sys.argv[1], open(sys.argv[2], "w")
def psi(name):
    try: return [l.split("total=")[1].strip() for l in open(cg + "/" + name)][:2]
    except Exception: return ["0", "0"]
def mem():
    try: d = dict(l.split() for l in open(cg + "/memory.stat")); return [d["anon"], d["file"]]
    except Exception: return ["0", "0"]
while True:
    try: cpu = [l.split()[1] for l in open(cg + "/cpu.stat")][:3]          # total, in the program (user), in Linux (system)
    except Exception: break
    out.write("\t".join([str(time.monotonic_ns()), cpu[0]] + psi("memory.pressure") + psi("io.pressure") + cpu[1:] + mem()) + "\n"); out.flush()
    time.sleep(0.1)
