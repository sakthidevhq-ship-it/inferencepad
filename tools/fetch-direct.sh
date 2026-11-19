#!/usr/bin/env bash
# Download a file with O_DIRECT writes (data does not sit in the RAM page cache), then verify its sha256
# with a direct read. Needed because this machine has faulty RAM pages (see LOG.md, 2026-11-20).
# usage: tools/fetch-direct.sh <url> <dest> <expected-sha256>
set -uo pipefail
url=$1; dest=$2; want=$3
curl -sL --retry 5 "$url" | dd of="$dest.part" bs=16M iflag=fullblock oflag=direct status=none
got=$(dd if="$dest.part" bs=16M iflag=direct status=none | sha256sum | cut -c1-64)
if [[ $got == "$want" ]]; then mv "$dest.part" "$dest"; echo "OK $dest $got"; else echo "MISMATCH got $got want $want (kept $dest.part)"; exit 1; fi
