#!/usr/bin/env python3
"""What the SSD delivers when asked for whole expert slices directly (no file cache, no page faults).
Reads random 4.4 MB pieces of the model file with direct I/O, from 1..N threads at once.
Usage: tools/ssdceil.py <model.gguf> [total MB per test=1500]"""
import mmap, os, random, sys, threading, time
path = sys.argv[1]; total = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
size = os.path.getsize(path); random.seed(1)
def test(piece, threads):
    n = int(total * 1048576 / piece); offs = [random.randrange(0, (size - piece) // 4096) * 4096 for _ in range(n)]
    lock = threading.Lock(); it = iter(offs)
    def work():
        fd = os.open(path, os.O_RDONLY | os.O_DIRECT); buf = mmap.mmap(-1, piece)
        while True:
            with lock: o = next(it, None)
            if o is None: break
            os.preadv(fd, [buf], o)
        os.close(fd)
    t = time.monotonic(); th = [threading.Thread(target=work) for _ in range(threads)]
    [x.start() for x in th]; [x.join() for x in th]; dt = time.monotonic() - t
    return n * piece / 1048576 / dt, dt / n * 1000 * threads
print("piece      threads   MB/s    ms per piece")
for piece, lab in ((4096 * 1077, "4.4 MB (one expert slice)"), (1 << 20, "1 MB"), (128 << 10, "128 KB (today's read-ahead)")):
    for th in (1, 2, 4, 8, 12):
        mbs, ms = test(piece, th); print("%-28s %2d   %6.0f   %6.2f" % (lab, th, mbs, ms)); sys.stdout.flush()
