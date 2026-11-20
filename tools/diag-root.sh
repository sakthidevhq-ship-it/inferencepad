#!/usr/bin/env bash
# Read-only root diagnostics for the RAM fault. Changes nothing.
cd "$(dirname "$0")/.."
echo "== memory modules"; dmidecode -t memory | grep -E "^\s+(Size|Locator|Bank Locator|Type|Speed|Configured Memory Speed|Manufacturer|Part Number|Form Factor):" | sed "s/^\s*//" | paste -sd"|" | sed "s/|Size:/\nSize:/g"
echo "== System RAM ranges"; grep -i "System RAM" /proc/iomem
echo "== kernel cmdline"; cat /proc/cmdline; grep -E "^GRUB_CMDLINE" /etc/default/grub
echo "== memtest86+"; dpkg -l memtest86+ 2>/dev/null | grep ^ii || echo "not installed"; ls /boot | grep -i memtest; grep -c "menuentry" /boot/grub/grub.cfg; grep -i "menuentry.*mem" /boot/grub/grub.cfg | cut -c1-90
echo "== secure boot"; mokutil --sb-state 2>/dev/null
echo "== machine"; dmidecode -s system-version; dmidecode -s system-product-name; dmidecode -s bios-version
echo "== hardware error counters"; grep -H . /sys/devices/system/edac/mc/*/ce_count 2>/dev/null || echo "no EDAC (expected: no ECC)"; grep -E "HardwareCorrupted" /proc/meminfo
echo "== bad pages"; python3 tools/badpages.py models/gpt-oss-20b-Q4_K_M.gguf 4
