#!/usr/bin/env bash
# Read-only: regenerate the GRUB menu into /tmp and diff it against the live one. Changes nothing in /boot or /etc.
echo "== os-prober settings"; grep -rn "OS_PROBER" /etc/default/grub /etc/default/grub.d/ 2>/dev/null
echo "== menu entries now"; grep -E "^\s*(menuentry|submenu) " /boot/grub/grub.cfg | sed -E "s/ --class.*//; s/^\s+/  /"
echo "== EFI boot order"; efibootmgr | grep -E "BootCurrent|BootOrder|Boot[0-9A-F]{4}" | cut -c1-70
grub-mkconfig -o /tmp/grub.cfg.dryrun 2>/tmp/grub-dryrun.err
echo "== regenerate with NO change: diff vs live (empty = identical)"; diff /boot/grub/grub.cfg /tmp/grub.cfg.dryrun | head -20
grep -iE "windows|os-prober" /tmp/grub-dryrun.err | head -5
