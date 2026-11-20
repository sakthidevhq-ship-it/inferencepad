#!/usr/bin/env python3
"""Byte-diff two GGUF files of the same size and say which tensor every differing byte sits in.
usage: tools/diffgguf.py <clean.gguf> <other.gguf>"""
import struct, sys

def read_tensors(path):
    f = open(path, "rb")
    rd = lambda fmt: struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]
    def rstr(): return f.read(rd("Q")).decode("utf-8", "replace")
    SC = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
    def rval(t):
        if t in SC: return rd(SC[t])
        if t == 8: return rstr()
        if t == 9:
            it, n = rd("I"), rd("Q")
            if it in SC:
                size = struct.calcsize("<" + SC[it]); f.seek(n * size, 1); return f"<{n} items>"
            return [rval(it) for _ in range(n)] and f"<{n} items>"
        raise ValueError(t)
    assert f.read(4) == b"GGUF"; rd("I"); nt, nkv = rd("Q"), rd("Q")
    align = 32
    for _ in range(nkv):
        k = rstr(); v = rval(rd("I"))
        if k == "general.alignment": align = v
    ts = []
    for _ in range(nt):
        name = rstr(); nd = rd("I"); dims = [rd("Q") for _ in range(nd)]; typ = rd("I"); off = rd("Q")
        ts.append([name, dims, typ, off])
    base = (f.tell() + align - 1) // align * align
    ts.sort(key=lambda t: t[3])
    end = f.seek(0, 2)
    out = []
    for i, (name, dims, typ, off) in enumerate(ts):
        nxt = ts[i + 1][3] + base if i + 1 < len(ts) else end
        out.append((base + off, nxt, name, dims, typ))
    return base, out

a, b = sys.argv[1], sys.argv[2]
base, tensors = read_tensors(a)
print(f"tensor data starts at {base:#x}; {len(tensors)} tensors")
B = 64 << 20; diffs = []
with open(a, "rb") as fa, open(b, "rb") as fb:
    off = 0
    while True:
        ca, cb = fa.read(B), fb.read(B)
        if not ca: break
        if ca != cb:
            for i in range(0, len(ca), 4096):
                if ca[i:i + 4096] != cb[i:i + 4096]:
                    for j in range(i, min(i + 4096, len(ca))):
                        if ca[j] != cb[j]: diffs.append((off + j, ca[j], cb[j]))
        off += len(ca)
print(f"{len(diffs)} differing byte(s)")
import bisect
starts = [t[0] for t in tensors]
print("file_offset   clean->other  xor   byte-in-64B-line  tensor (dims, ggml type)  offset-in-tensor")
for o, x, y in diffs:
    if o < base: where = "HEADER / metadata"
    else:
        s, e, name, dims, typ = tensors[bisect.bisect_right(starts, o) - 1]
        where = f"{name} {dims} type={typ}  +{o - s:#x} of {e - s:#x}"
    print(f"{o:#013x} {x:02x}->{y:02x}        {x ^ y:#04x}  {o % 64:#04x}              {where}")
