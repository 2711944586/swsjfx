"""Restore the two full-size frozen snapshots without overwriting local changes."""

import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile


SNAPSHOTS = Path(__file__).resolve().parents[1] / "data" / "snapshot"
NAMES = ("research.json", "scenario-monthly.csv")


def verified(path, spec):
    if path.stat().st_size != spec["bytes"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == spec["sha256"]


def main():
    records = json.loads((SNAPSHOTS / "compressed-snapshots.json").read_text(encoding="utf-8"))
    for name in NAMES:
        path = SNAPSHOTS / name
        spec = records[name]
        if path.exists():
            if not verified(path, spec):
                raise SystemExit(f"Existing {name} differs; refusing to overwrite it.")
            print(f"Verified {name}")
            continue
        temp = None
        try:
            with NamedTemporaryFile(dir=SNAPSHOTS, delete=False) as output:
                temp = Path(output.name)
                with gzip.open(SNAPSHOTS / f"{name}.gz", "rb") as source:
                    shutil.copyfileobj(source, output)
            if not verified(temp, spec):
                raise SystemExit(f"Snapshot checksum mismatch: {name}")
            # Rename without clobbering on Windows; use a hard link with the same
            # no-clobber semantics on other platforms.
            if os.name == "nt":
                temp.rename(path)
            else:
                path.hardlink_to(temp)
            print(f"Restored and verified {name}")
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
