#!/usr/bin/env python3
# nfsum.py <suite dir> ... : per suite, speed next to temperatures and SSD throughput.
import sys, re, os, statistics as st

def med(v): return st.median(v) if v else float('nan')

print(f"{'suite':14} {'tok/s':>6} {'p.min':>5} {'p.max':>5} {'prompt s':>8} {'MB/tok':>6} {'MB/s':>5} | {'ssd mean':>8} {'max':>4} {'>=65C':>5} | {'cpu C':>5} {'MHz':>5} | start-end")
for d in sys.argv[1:]:
    name = os.path.basename(d.rstrip('/'))
    out = open(d.rstrip('/') + '.out').read()
    rows = re.findall(r'p(\d+): prompt (\d+) tok ([\d.]+)s \| gen (\d+) tok ([\d.]+)s ([\d.]+) tok/s \| finish=(\w+) \| SSD (\d+) MB, (\d+)-(\d+) C', out)
    tok = sum(int(r[3]) for r in rows); gs = sum(float(r[4]) for r in rows)
    mb = sum(int(r[7]) for r in rows); ps = [float(r[2]) for r in rows]
    per = [float(r[5]) for r in rows]
    ssd, cpu, mhz = [], [], []
    # use samples from the first request on
    t0 = None
    m = re.search(r'req_start_ns=(\d+)', open(os.path.join(d, 'p01', 'meta.txt')).read())
    if m: t0 = int(m.group(1))
    for line in open(os.path.join(d, 'temp.tsv')):
        f = line.split()
        if len(f) < 4: continue
        if t0 and int(f[0]) < t0: continue
        ssd.append(int(f[1])); cpu.append(int(f[2])); mhz.append(int(f[3]))
    hot = 100 * sum(1 for x in ssd if x >= 65) / max(1, len(ssd))
    print(f"{name:14} {tok/gs:6.2f} {min(per):5.2f} {max(per):5.2f} {st.mean(ps):8.1f} {mb/tok:6.0f} {mb/gs:5.0f} | {st.mean(ssd):8.1f} {max(ssd):4d} {hot:4.0f}% | {st.mean(cpu):5.1f} {st.mean(mhz):5.0f} | {rows[0][8]}-{rows[-1][9]} C  n={len(rows)} tok={tok}")
