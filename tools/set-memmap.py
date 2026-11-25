#!/usr/bin/env python3
"""Run as root. Sets (adds or replaces) the kernel memmap exclusion on the normal Ubuntu boot entries.
usage: sudo tools/set-memmap.py 'memmap=640M$0x3d0000000'
Saves the current /etc/default/grub and /boot/grub/grub.cfg as .bak-prev, regenerates the menu, verifies, and
restores .bak-prev if anything looks wrong. Does NOT reboot. The untouched originals stay in .bak-ramfix."""
import os, re, shutil, subprocess, sys
PARAM = sys.argv[1]
assert re.fullmatch(r"memmap=\d+[MG]\$0x[0-9a-f]+", PARAM), "expected memmap=<size>M$0x<start>"
IN_DEFAULT = PARAM.replace("$", r"\\\$")   # /etc/default/grub is shell-sourced, then GRUB parses it again
IN_CFG = PARAM.replace("$", r"\$")         # how it must appear in grub.cfg
D, C = "/etc/default/grub", "/boot/grub/grub.cfg"
for p in (D, C):
    shutil.copy2(p, p + ".bak-prev")
s = open(D).read()
def fix(m):
    body = re.sub(r'\s*memmap=[^ "]+', "", m.group(2)).strip()
    return m.group(1) + (body + " " + IN_DEFAULT).strip() + m.group(3)
new, n = re.subn(r'^(GRUB_CMDLINE_LINUX_DEFAULT=")([^"]*)(")', fix, s, flags=re.M)
if n != 1:
    sys.exit("could not find exactly one GRUB_CMDLINE_LINUX_DEFAULT line")
open(D, "w").write(new)
print("== /etc/default/grub now:")
print(next(l for l in new.splitlines() if l.startswith("GRUB_CMDLINE_LINUX_DEFAULT")))
env = dict(os.environ)
for line in open("/etc/default/locale"):
    if "=" in line:
        k, v = line.strip().split("=", 1); env[k] = v.strip('"')
r = subprocess.run(["update-grub"], env=env, capture_output=True, text=True)
print("== update-grub exit", r.returncode); print(r.stderr.strip()[-400:])
cfg = open(C).read()
lines = [l.strip() for l in cfg.splitlines() if l.strip().startswith("linux") and "vmlinuz" in l]
ok = bool(lines)
print("== kernel lines in the new menu:")
for l in lines:
    has = IN_CFG in l; rec = "recovery" in l
    print(("  [excl] " if has else "  [none] ") + l[:60] + " ... " + l[-45:])
    if rec and "memmap" in l: ok = False
    if not rec and not has: ok = False
    if l.count("memmap") > (1 if has else 0): ok = False
print("== memtest entries:", sum(1 for l in cfg.splitlines() if "memtest" in l and l.strip().startswith("linux")))
print("== Windows entry present:", "Windows Boot Manager" in cfg)
if not ok or r.returncode or "Windows Boot Manager" not in cfg:
    shutil.copy2(D + ".bak-prev", D); shutil.copy2(C + ".bak-prev", C)
    sys.exit("VERIFICATION FAILED: restored the previous files, nothing changed")
print("VERIFIED: normal entries carry", PARAM, "- recovery entries carry none. Takes effect at next boot.")
