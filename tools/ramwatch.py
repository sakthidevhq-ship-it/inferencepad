#!/usr/bin/env python3
"""Watch which experts of a GGUF model are in RAM, from outside the server (a separate process, outside any RAM cap).
It maps the model file itself and asks Linux which pages are in the file cache; it never reads the weights.
Usage: tools/ramwatch.py <model.gguf> [--shm /dev/shm/expert-ram] [--log ram.bin] [--interval 0.02]
  --shm  file kept up to date with one byte per layer x expert = percent of that expert in RAM (read by the routing policy)
  --log  timeline: repeated records of <8-byte sweep start ns><8-byte sweep end ns><layers*experts bytes> (monotonic clock),
         read by tools/experts.py
One sweep over the 10 GB of experts takes about 0.2 s of one CPU core, so the picture is up to that much out of date."""
import ctypes, mmap, os, re, struct, sys, time
a = sys.argv[1:]; path = a[0]
opt = lambda k, dflt: a[a.index(k) + 1] if k in a else dflt
shm_path, log_path, interval = opt("--shm", "/dev/shm/expert-ram"), opt("--log", None), float(opt("--interval", "0.02"))

def tensors(path):
    f = open(path, "rb"); rd = lambda fmt: struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))
    assert f.read(4) == b"GGUF"; (ver,) = rd("I"); n_t, n_kv = rd("QQ")
    rstr = lambda: f.read(rd("Q")[0]).decode("utf-8", "replace")
    SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    def val(t):
        if t == 8: return rstr()
        if t == 9:
            (et,) = rd("I"); (n,) = rd("Q")
            if et in SZ: f.seek(SZ[et] * n, 1); return None
            return [val(et) for _ in range(n)]
        b = f.read(SZ[t]); return int.from_bytes(b, "little") if t in (4, 5, 10, 11, 0, 1, 2, 3) else None
    align = 32
    for _ in range(n_kv):
        k = rstr(); (t,) = rd("I"); v = val(t)
        if k == "general.alignment": align = v
    infos = []
    for _ in range(n_t):
        name = rstr(); (nd,) = rd("I"); dims = rd("%dQ" % nd); (ty,) = rd("I"); (off,) = rd("Q"); infos.append((name, dims, off))
    start = (f.tell() + align - 1) // align * align; size = os.path.getsize(path)
    infos.sort(key=lambda x: x[2]); out = {}
    for i, (name, dims, off) in enumerate(infos):
        end = infos[i + 1][2] if i + 1 < len(infos) else size - start
        out[name] = (start + off, end - off, dims)
    return out

T = tensors(path)
layers = {}
for name, (off, nbytes, dims) in T.items():
    m = re.match(r"blk\.(\d+)\.ffn_(gate|up|down)_exps\.weight", name)
    if m: layers.setdefault(int(m.group(1)), []).append((off, nbytes, dims[-1]))
n_layer = max(layers) + 1; n_exp = layers[0][0][2]
libc = ctypes.CDLL(None, use_errno=True)
libc.mmap.restype = ctypes.c_void_p; libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
fd = os.open(path, os.O_RDONLY); fsize = os.path.getsize(path)
base = libc.mmap(None, fsize, 1, 1, fd, 0)        # PROT_READ, MAP_SHARED; nothing is read through it
assert base and base != ctypes.c_void_p(-1).value, "mmap failed"
plan = []                                           # per layer: [(page-aligned address, length, buffer, [(first page, last page) per expert])]
for l in range(n_layer):
    row = []
    for off, nbytes, ne in layers[l]:
        a0 = off // 4096 * 4096; ln = (off + nbytes + 4095) // 4096 * 4096 - a0; per = nbytes // ne
        sl = [((off - a0 + e * per) // 4096, (off - a0 + (e + 1) * per + 4095) // 4096) for e in range(ne)]
        row.append((base + a0, ln, (ctypes.c_ubyte * (ln // 4096))(), sl))
    plan.append(row)
with open(shm_path, "wb") as f: f.write(bytes(n_layer * n_exp))
sf = open(shm_path, "r+b"); shm = mmap.mmap(sf.fileno(), n_layer * n_exp)
log = open(log_path, "wb") if log_path else None
out = bytearray(n_layer * n_exp); first = True
while True:
    t0 = time.monotonic_ns()
    for l in range(n_layer):
        tin = [0] * n_exp; tot = [0] * n_exp
        for addr, ln, buf, sl in plan[l]:
            if libc.mincore(addr, ln, buf) != 0: continue
            b = bytes(buf)
            for e, (x, y) in enumerate(sl): tin[e] += b.count(1, x, y); tot[e] += y - x
        for e in range(n_exp): out[l * n_exp + e] = 100 * tin[e] // max(tot[e], 1)
        shm[l * n_exp:(l + 1) * n_exp] = out[l * n_exp:(l + 1) * n_exp]     # publish layer by layer so readers see fresh data sooner
    if log: log.write(struct.pack("<qq", t0, time.monotonic_ns()) + out); log.flush()
    if first: sys.stderr.write("ramwatch: %d layers x %d experts, one sweep %.0f ms\n" % (n_layer, n_exp, (time.monotonic_ns() - t0) / 1e6)); sys.stderr.flush(); first = False
    time.sleep(interval)
