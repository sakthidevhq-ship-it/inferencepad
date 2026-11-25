#!/usr/bin/env python3
"""Run as root. Like badpages.py, but over several files, and it reports how much physical RAM was actually tested.
For each file: compare the copy cached in RAM (mmap) with a direct read from the SSD, 64 MB at a time, and note the
physical address of every page compared. Bad pages are listed; coverage is printed per GiB of physical address.
usage: sudo tools/ramcover.py <file> [<file> ...]"""
import mmap, os, struct, sys
B = 64 << 20
tested = bytearray(1 << 23)            # one byte per physical 4K page, up to 32 GiB
bad = {}
pm = open("/proc/self/pagemap", "rb", buffering=0)
buf = mmap.mmap(-1, B)
for f in sys.argv[1:]:
    f = os.path.abspath(f); size = os.path.getsize(f)
    fd = os.open(f, os.O_RDONLY); mm = mmap.mmap(fd, 0, prot=mmap.PROT_READ)
    start = next(int(l.split("-")[0], 16) for l in open("/proc/self/maps") if l.rstrip().endswith(f))
    dfd = os.open(f, os.O_RDONLY | os.O_DIRECT)
    nbad0 = len(bad)
    for off in range(0, size, B):
        n = os.preadv(dfd, [buf], off); d = buf[:n]; c = mm[off:off + n]
        npg = (n + 4095) // 4096
        pm.seek((start + off) // 4096 * 8)
        ents = struct.unpack("<%dQ" % npg, pm.read(8 * npg))
        for e in ents:
            if e >> 63: tested[e & ((1 << 55) - 1)] = 1
        if c != d:
            for i in range(0, n, 4096):
                if c[i:i + 4096] != d[i:i + 4096]:
                    e = ents[i // 4096]; pfn = e & ((1 << 55) - 1) if e >> 63 else -1
                    bits = sorted({(j - i) % 64 * 8 + (c[j] ^ d[j]).bit_length() - 1 for j in range(i, min(i + 4096, n)) if c[j] != d[j]})
                    bad[pfn] = (os.path.basename(f), off + i, bits)
    print("%s: %d bad page(s)" % (os.path.basename(f), len(bad) - nbad0), flush=True)
    mm.close(); os.close(fd); os.close(dfd)
total_kb = int(next(l for l in open("/proc/meminfo") if l.startswith("MemTotal")).split()[1])
n = sum(tested)
print("distinct physical pages tested: %d = %.2f GiB = %.0f%% of the %.2f GiB Linux can use" % (n, n * 4096 / 2**30, 100 * n * 4 / total_kb, total_kb / 2**20))
print("coverage by physical address:")
per = 1 << 18                           # pages per GiB
for g in range(0, len(tested) // per):
    k = sum(tested[g * per:(g + 1) * per])
    if k: print("  %2d-%2d GiB: %5.0f MiB tested  %s" % (g, g + 1, k * 4 / 1024, "#" * round(k * 40 / per)))
print("bad pages: %d" % len(bad))
for pfn in sorted(bad):
    print("  %#014x  %s +%#x  bits %s" % (pfn * 4096, *bad[pfn]))
