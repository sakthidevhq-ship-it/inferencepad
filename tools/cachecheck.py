#!/usr/bin/env python3
"""Compare a file read through the RAM page cache with the same bytes read straight from the SSD (O_DIRECT).
Any difference means data changed while sitting in RAM. usage: cachecheck.py <file> [passes]"""
import os, mmap, sys
f = sys.argv[1]; passes = int(sys.argv[2]) if len(sys.argv) > 2 else 2
B = 64 << 20; size = os.path.getsize(f)
dfd = os.open(f, os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, B)
for p in range(passes):
    bad = 0
    with open(f, "rb") as g:
        for off in range(0, size, B):
            n = os.preadv(dfd, [buf], off); d = buf[:n]; c = g.read(n)
            if c != d:
                for i in range(0, n, 4096):
                    if c[i:i+4096] != d[i:i+4096]:
                        bad += 1
                        det = [f"+{j-i:#05x}:{d[j]:02x}->{c[j]:02x}" for j in range(i, min(i+4096, n)) if c[j] != d[j]]
                        print(f"  pass {p+1} file offset {off+i:#x}: {len(det)} byte(s) differ: {str.join(chr(32), det[:6])}")
    print(f"pass {p+1}: {bad} bad 4K page(s) out of {size//4096}", flush=True)
