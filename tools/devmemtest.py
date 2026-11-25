#!/usr/bin/env python3
"""Run as root. CPU-only test of the known-bad RAM pages, which are fenced off from Linux by memmap=.
For every page listed in a badpages output file: write data into the physical page through /dev/mem, push it out of
the CPU cache, read it back, compare. Data used: the model's real bytes for that page, their inverse, 00, FF, AA, 55.
Refuses to touch anything outside the excluded range. Nothing else uses this memory, so writing there is safe.
usage: sudo tools/devmemtest.py <badpages.txt> <model.gguf> [rounds]"""
import mmap, os, re, sys, time
LO, HI = 0x3d0000000, 0x3f8000000
assert "memmap=640M$0x3d0000000" in open("/proc/cmdline").read(), "exclusion not active; refusing"
for l in open("/proc/iomem"):
    m = re.match(r"\s*([0-9a-f]+)-([0-9a-f]+) : System RAM", l)
    if m: assert int(m[2], 16) < LO or int(m[1], 16) >= HI, "range overlaps System RAM; refusing"
pages = []
for l in open(sys.argv[1]):
    m = re.match(r"(0x[0-9a-f]+) (0x[0-9a-f]+) ", l)
    if m: pages.append((int(m[1], 16), int(m[2], 16)))
assert pages and all(LO <= p < HI - 4096 for p, _ in pages), "a page lies outside the excluded range; refusing"
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 3
bad = {p for p, _ in pages}
ctrl = [(p + 0x40000, o) for p, o in pages if p + 0x40000 not in bad and LO <= p + 0x40000 < HI - 4096]  # 256 KB away
dfd = os.open(sys.argv[2], os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, 4096)
def truth(off):
    os.preadv(dfd, [buf], off); return bytes(buf[:4096])
data = {p: truth(o) for p, o in pages + ctrl}
def evict():
    x = bytearray(96 << 20); y = bytes(x); del x, y          # stream 96 MB through the 8 MB CPU cache
def run(label, flags):
    fd = os.open("/dev/mem", os.O_RDWR | flags)
    maps = {p: mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=p) for p, _ in pages + ctrl}
    print("== %s: %d known-bad pages, %d control pages nearby" % (label, len(pages), len(ctrl)), flush=True)
    for name, f in [("model bytes", lambda d: d), ("model bytes inverted", lambda d: bytes(b ^ 0xFF for b in d)),
                    ("all 00", lambda d: bytes(4096)), ("all FF", lambda d: b"\xff" * 4096),
                    ("AA", lambda d: b"\xaa" * 4096), ("55", lambda d: b"\x55" * 4096)]:
        nb = nc = bits = 0; where = set()
        for r in range(rounds):
            want = {p: f(data[p]) for p in maps}
            for p, m in maps.items(): m[:] = want[p]
            for wait in (0, 2, 20):
                time.sleep(wait); evict()
                for p, m in maps.items():
                    got = m[:]
                    if got != want[p]:
                        diff = [(i, got[i] ^ want[p][i]) for i in range(4096) if got[i] != want[p][i]]
                        bits += sum(bin(x).count("1") for _, x in diff)
                        where.update((i % 64, x) for i, x in diff)
                        if p in bad: nb += 1
                        else: nc += 1
        print("  %-22s %d rounds x 3 reads: bad-page mismatches %d, control mismatches %d, flipped bits %d %s"
              % (name, rounds, nb, nc, bits, sorted(where)[:6] if where else ""), flush=True)
    for m in maps.values(): m.close()
    os.close(fd)
run("cached mapping", 0)
run("uncached mapping (O_SYNC)", os.O_SYNC)
