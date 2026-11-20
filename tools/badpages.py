#!/usr/bin/env python3
"""Run as root. Finds RAM pages that corrupt data: compares a file as cached in RAM (mmap) with the same bytes
read straight from the SSD (O_DIRECT), and prints the physical address of every page that differs.
usage: sudo tools/badpages.py <file> [passes]"""
import mmap, os, struct, sys
f = os.path.abspath(sys.argv[1]); passes = int(sys.argv[2]) if len(sys.argv) > 2 else 3
size = os.path.getsize(f); B = 64 << 20
fd = os.open(f, os.O_RDONLY); mm = mmap.mmap(fd, 0, prot=mmap.PROT_READ)
start = next(int(l.split("-")[0], 16) for l in open("/proc/self/maps") if l.rstrip().endswith(f))
dfd = os.open(f, os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, B)
pm = open("/proc/self/pagemap", "rb", buffering=0)
seen = {}
for p in range(passes):
    for off in range(0, size, B):
        n = os.preadv(dfd, [buf], off); d = buf[:n]; c = mm[off:off + n]
        if c == d: continue
        for i in range(0, n, 4096):
            if c[i:i + 4096] != d[i:i + 4096]:
                pm.seek((start + off + i) // 4096 * 8); e = struct.unpack("<Q", pm.read(8))[0]
                pfn = e & ((1 << 55) - 1) if e >> 63 else None
                bits = sorted({(j - i) % 64 * 8 + (c[j] ^ d[j]).bit_length() - 1 for j in range(i, min(i + 4096, n)) if c[j] != d[j]})
                key = pfn; s = seen.setdefault(key, {"passes": set(), "off": off + i, "bits": set()})
                s["passes"].add(p); s["bits"].update(bits)
    print(f"pass {p+1} done, {len(seen)} distinct bad page(s) so far", flush=True)
print("phys_addr      file_offset   passes  bit-in-64-byte-line")
for pfn in sorted(k for k in seen if k is not None):
    s = seen[pfn]; print(f"{pfn*4096:#014x} {s["off"]:#013x} {len(s["passes"])}/{passes}     {sorted(s["bits"])}")
if None in seen: print("some pages had no PFN (not present)")
