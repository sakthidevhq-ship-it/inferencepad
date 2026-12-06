#!/usr/bin/env python3
"""Sample SSD and CPU temperature and CPU frequency every 2 seconds.
Usage: tools/tempwatch.py <disk e.g. nvme1n1> <out.tsv>
Columns: monotonic ns | SSD C | CPU C | mean frequency of CPUs 0-3 in MHz
The SSD slows down when hot (LOG.md, 2026-12-06: 284 MB/s at 66 C, 1.1 GB/s at 51 C), so every capped run needs this next to its speed."""
import glob, sys, time
disk, out = sys.argv[1], open(sys.argv[2], "w")
ssd = glob.glob("/sys/block/%s/device/hwmon*/temp1_input" % disk)
cpu = [h + "/temp1_input" for h in glob.glob("/sys/class/hwmon/hwmon*") if open(h + "/name").read().strip() == "k10temp"]
def rd(paths, div):
    try: return "%.0f" % (int(open(paths[0]).read()) / div)
    except Exception: return "0"
def freq():
    try: return "%.0f" % (sum(int(open("/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq" % c).read()) for c in range(4)) / 4000)
    except Exception: return "0"
while True:
    out.write("\t".join([str(time.monotonic_ns()), rd(ssd, 1000), rd(cpu, 1000), freq()]) + "\n"); out.flush()
    time.sleep(2)
