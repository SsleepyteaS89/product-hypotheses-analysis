#!/usr/bin/env python3
"""Recursively extract all .zip archives under a root into sibling dirs."""
import sys, zipfile, shutil
from pathlib import Path

root = Path(sys.argv[1]).resolve()
seen = set()
total = 0

while True:
    new_found = 0
    for zp in sorted(root.rglob("*.zip")) + sorted(root.rglob("*.ZIP")):
        zp = zp.resolve()
        if zp in seen:
            continue
        # skip zips that live inside an extraction output dir we created
        seen.add(zp)
        dest = zp.parent / (zp.stem + "__unzipped")
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zp) as z:
                z.extractall(dest)
            total += 1
            new_found += 1
        except zipfile.BadZipFile as e:
            print(f"BAD ZIP: {zp}: {e}", file=sys.stderr)
        except Exception as e:
            print(f"ERROR: {zp}: {e}", file=sys.stderr)
    if new_found == 0:
        break

print(f"Extracted {total} zip archives under {root}")
