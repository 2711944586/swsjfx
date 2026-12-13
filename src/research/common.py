"""Paths and build utilities for the read-only research edition."""

import hashlib
import json
from src.project_paths import BUILD, DATA, EVIDENCE as SNAPSHOT, FIGURES, REGISTRY, ROOT, SOURCES

MANIFEST = DATA / 'manifest'
WAREHOUSE = DATA / 'warehouse'
OUTPUT = BUILD / 'research'
TABLES = DATA / 'research' / 'tables'
AUDIT = DATA / 'research' / 'audit'
CHINA_RAW = DATA / 'raw' / 'china'
CLAIMS = ROOT / 'docs' / 'upgrade' / 'claim_registry.csv'
FIGURE_REGISTRY = ROOT / 'docs' / 'upgrade' / 'figure_registry.csv'
TEX = OUTPUT / 'publication'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
    temp.replace(path)


def fingerprint(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()
