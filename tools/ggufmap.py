#!/usr/bin/env python3
"""Map a GGUF file: key settings, then every tensor grouped by kind with sizes.
Usage: tools/ggufmap.py <file.gguf> [-v]   (-v lists every tensor)"""
import os, re, struct, sys
from collections import defaultdict
path = sys.argv[1]; verbose = "-v" in sys.argv
f = open(path, "rb")
def rd(fmt):
    return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]
def rstr():
    return f.read(rd("Q")).decode("utf-8", "replace")
SC = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
def rval(t):
    if t in SC: return rd(SC[t])
    if t == 8: return rstr()
    if t == 9:
        et = rd("I"); n = rd("Q")
        vals = [rval(et) for _ in range(n)]
        return vals if n <= 8 else "[%d items]" % n
    raise ValueError(t)
assert f.read(4) == b"GGUF"
ver = rd("I"); nt = rd("Q"); nkv = rd("Q")
kv = {}
for _ in range(nkv):
    k = rstr(); kv[k] = rval(rd("I"))
tens = []
for _ in range(nt):
    name = rstr(); nd = rd("I"); dims = [rd("Q") for _ in range(nd)]; typ = rd("I"); off = rd("Q")
    tens.append([name, dims, typ, off, 0])
align = kv.get("general.alignment", 32)
data0 = (f.tell() + align - 1) // align * align
size = os.path.getsize(path)
order = sorted(tens, key=lambda t: t[3])
for i, t in enumerate(order):
    t[4] = (order[i + 1][3] if i + 1 < len(order) else size - data0) - t[3]
TY = {0: "F32", 1: "F16", 2: "Q4_0", 6: "Q5_0", 8: "Q8_0", 12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 39: "MXFP4"}
print("file %.2f GB, header+metadata %.1f MB, %d tensors" % (size / 1e9, data0 / 1e6, nt))
for k, v in kv.items():
    if not k.startswith("tokenizer.") or k.endswith("model"):
        print("  %-45s %s" % (k, str(v)[:70]))
def kind(n):
    n = re.sub(r"^blk\.\d+\.", "blk.N.", n)
    return n
g = defaultdict(lambda: [0, 0, None, None])
for name, dims, typ, off, sz in tens:
    e = g[kind(name)]; e[0] += 1; e[1] += sz; e[2] = dims; e[3] = TY.get(typ, str(typ))
print("\n%-34s %5s %10s %6s  %-6s %s" % ("kind", "count", "total MB", "%file", "type", "shape of one"))
for k, e in sorted(g.items(), key=lambda x: -x[1][1]):
    print("%-34s %5d %10.1f %6.2f  %-6s %s" % (k, e[0], e[1] / 1e6, 100 * e[1] / size, e[3], e[2]))
if verbose:
    for name, dims, typ, off, sz in order:
        print("%12d %10.2f MB %-6s %-40s %s" % (data0 + off, sz / 1e6, TY.get(typ, str(typ)), name, dims))
