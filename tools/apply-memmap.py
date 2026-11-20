#!/usr/bin/env python3
"""Run as root. Adds a kernel memmap exclusion for the faulty RAM region to the normal Ubuntu boot entry.
Backs up /etc/default/grub and /boot/grub/grub.cfg first, regenerates the menu, and verifies the result.
Does NOT reboot. Undo: restore the two .bak-ramfix files (or delete the memmap word and run update-grub)."""
import os, re, shutil, subprocess, sys

PARAM = "memmap=128M$0x3ea000000"          # what the kernel must receive
IN_DEFAULT = PARAM.replace("$", r"\\\$")   # /etc/default/grub is shell-sourced, then GRUB parses it again
IN_CFG = PARAM.replace("$", r"\$")         # how it must appear in grub.cfg
D, C = "/etc/default/grub", "/boot/grub/grub.cfg"

for p in (D, C):
    if not os.path.exists(p + ".bak-ramfix"):
        shutil.copy2(p, p + ".bak-ramfix")

s = open(D).read()
if "memmap=" in s:
    sys.exit("a memmap= entry already exists in /etc/default/grub; not touching it")
new, n = re.subn(r'^(GRUB_CMDLINE_LINUX_DEFAULT=")([^"]*)(")',
                 lambda m: m.group(1) + (m.group(2) + " " + IN_DEFAULT).strip() + m.group(3), s, flags=re.M)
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
print("== update-grub exit", r.returncode); print(r.stderr.strip()[-600:])

cfg = open(C).read()
lines = [l.strip() for l in cfg.splitlines() if l.strip().startswith("linux") and "vmlinuz" in l]
ok = True
print("== kernel lines in the new menu:")
for l in lines:
    has = IN_CFG in l; rec = "recovery" in l
    print(("  [excl] " if has else "  [none] ") + l[:60] + " ... " + l[-45:])
    if rec and has: ok = False
    if not rec and not has: ok = False
    if "memmap" in l and not has: ok = False
print("== Windows entry present:", "Windows Boot Manager" in cfg)
if not ok or r.returncode or "Windows Boot Manager" not in cfg:
    shutil.copy2(D + ".bak-ramfix", D); shutil.copy2(C + ".bak-ramfix", C)
    sys.exit("VERIFICATION FAILED: restored both backups, nothing changed")
print("VERIFIED: normal entries carry the exclusion, recovery entries do not. Takes effect at next boot.")
