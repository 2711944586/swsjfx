"""Vector-first export with integrity receipts.

Every figure is written as PDF (primary), SVG (editable) and a 300 dpi PNG
(preview).  ``save`` refuses to return a receipt when a file is empty, when the
PDF header is wrong, or when the PNG is smaller than a thumbnail -- failures
surface at generation time rather than in the compiled report.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from matplotlib.figure import Figure

MIN_BYTES = {"pdf": 1024, "svg": 512, "png": 4096}


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(fig: Figure, directory: Path, stem: str, *, formats=("pdf", "svg", "png"),
         png_dpi: int = 300, metadata: dict | None = None) -> dict[str, object]:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written: dict[str, object] = {"stem": stem, "files": {}, "bytes": {}}
    pdf_metadata = {"Creator": "flight-study visualization system", "Producer": "Matplotlib"}
    pdf_metadata.update(metadata or {})
    for suffix in formats:
        target = directory / f"{stem}.{suffix}"
        kwargs = {"dpi": png_dpi} if suffix == "png" else {}
        if suffix == "pdf":
            kwargs["metadata"] = pdf_metadata
        fig.savefig(target, **kwargs)
        size = target.stat().st_size
        if size < MIN_BYTES[suffix]:
            raise RuntimeError(f"{target} is suspiciously small ({size} bytes)")
        if suffix == "pdf" and target.read_bytes()[:5] != b"%PDF-":
            raise RuntimeError(f"{target} is not a PDF")
        if suffix == "svg":
            head = target.read_text(encoding="utf-8", errors="replace")[:4000]
            if "<svg" not in head:
                raise RuntimeError(f"{target} is not valid SVG")
        written["files"][suffix] = str(target)
        written["bytes"][suffix] = size
        written[f"{suffix}_sha256"] = _sha256(target)
    return written


def receipt(records: list[dict], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
