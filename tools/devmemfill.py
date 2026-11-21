#!/usr/bin/env python3
"""Run as root. Fills the WHOLE fenced-off RAM range with model bytes using the CPU, then reads it back several times
over a few minutes. Unlike devmemtest.py this also puts realistic data in the neighbouring pages and waits longer.
Each known-bad page gets the same model bytes it held when it was caught flipping (from the badpages file).
usage: sudo tools/devmemfill.py <badpages.txt> <model.gguf> [minutes]"""
import mmap, os, re, sys, time
LO, HI = 0x3d0000000, 0x3f8000000
assert "memmap=640M$0x3d0000000" in open("/proc/cmdline").read(), "exclusion not active; refusing"
for l in open("/proc/iomem"):
    m = re.match(r"\s*([0-9a-f]+)-([0-9a-f]+) : System RAM", l)
    if m: assert int(m[2], 16) < LO or int(m[1], 16) >= HI, "range overlaps System RAM; refusing"
minutes = float(sys.argv[3]) if len(sys.argv) > 3 else 5
known = {}
for l in open(sys.argv[1]):
    m = re.match(r"(0x[0-9a-f]+) (0x[0-9a-f]+) ", l)
    if m: known[int(m[1], 16)] = int(m[2], 16)
size = HI - LO
B = 16 << 20
dfd = os.open(sys.argv[2], os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, B)
# reference copy: 640 MB of the model starting at 8 GiB into the file, with the known-bad pages' original bytes patched in
ref = bytearray(size)
for off in range(0, size, B):
    os.preadv(dfd, [buf], (8 << 30) + off); ref[off:off + B] = buf[:B]
pg = mmap.mmap(-1, 4096)
for p, fo in known.items():
    if LO <= p < HI:
        os.preadv(dfd, [pg], fo); ref[p - LO:p - LO + 4096] = pg[:4096]
fd = os.open("/dev/mem", os.O_RDWR)
mm = mmap.mmap(fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=LO)
def check(tag):
    x = bytearray(96 << 20); y = bytes(x); del x, y
    badpages = []
    for off in range(0, size, B):
        got = mm[off:off + B]
        if got != ref[off:off + B]:
            for i in range(0, B, 4096):
                if got[i:i + 4096] != ref[off + i:off + i + 4096]:
                    badpages.append(LO + off + i)
    k = sum(1 for p in badpages if p in known)
    print("%-28s mismatching pages: %d (of which previously known-bad: %d) %s"
          % (tag, len(badpages), k, " ".join(hex(p) for p in badpages[:6])), flush=True)
for rnd in range(2):
    t0 = time.time()
    mm[:] = ref if rnd == 0 else bytes(b ^ 0xFF for b in ref)
    if rnd == 1: ref = bytearray(b ^ 0xFF for b in ref)
    print("round %d (%s): wrote %d MB in %.1f s" % (rnd + 1, "model bytes" if rnd == 0 else "inverted", size >> 20, time.time() - t0), flush=True)
    check("  read back at once")
    for w in (30, 60 * minutes / 2, 60 * minutes / 2):
        time.sleep(w); check("  after %.0f s more" % w)
