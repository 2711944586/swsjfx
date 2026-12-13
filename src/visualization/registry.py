"""Figure registry: one row per unique empirical figure.

A row is accepted only when it answers a research question, names its data
source, sample and denominator, and points at existing vector files and a
source-data table whose SHA-256 matches.  The registry merges by ``figure_id``
so that regenerating one figure series never deletes another series.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

FIELDS = [
    "figure_id", "report_id", "title", "question", "role", "source", "data_snapshot",
    "dataset", "sample", "denominator", "uncertainty", "limitation", "script",
    "data", "source_sha256", "pdf", "svg", "bytes_pdf",
]

REQUIRED = ["figure_id", "report_id", "title", "question", "source", "dataset",
            "sample", "denominator", "script", "data", "pdf", "svg"]


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def validate(rows: list[dict], root: Path) -> list[str]:
    root = Path(root)
    problems: list[str] = []
    seen: set[str] = set()
    for row in rows:
        ident = row.get("figure_id", "")
        if not ident:
            problems.append("row without figure_id")
            continue
        if ident in seen:
            problems.append(f"duplicate figure_id {ident}")
        seen.add(ident)
        for field in REQUIRED:
            if not str(row.get(field, "")).strip():
                problems.append(f"{ident}: empty {field}")
        for field in ("data", "pdf", "svg"):
            value = row.get(field, "")
            if value and not (root / value).is_file():
                problems.append(f"{ident}: missing {field} -> {value}")
        if row.get("data") and row.get("source_sha256") and (root / row["data"]).is_file():
            if _sha256(root / row["data"]) != row["source_sha256"]:
                problems.append(f"{ident}: source data fingerprint mismatch")
    return problems


def write(path: Path, rows: list[dict], *, merge: bool = True, root: Path | None = None) -> dict:
    """Merge *rows* into the registry, replacing rows with the same figure_id."""
    path = Path(path)
    root = root or path.resolve().parents[2]
    existing = read(path) if merge else []
    order = [row["figure_id"] for row in existing]
    merged = {row["figure_id"]: row for row in existing}
    for row in rows:
        if row["figure_id"] not in merged:
            order.append(row["figure_id"])
        merged[row["figure_id"]] = row
    output = [merged[ident] for ident in order]
    problems = validate(output, root)
    if problems:
        raise ValueError("figure registry validation failed:\n  " + "\n  ".join(problems))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output)
    temp.replace(path)
    return {"rows": len(output), "new": len(rows), "path": str(path)}
