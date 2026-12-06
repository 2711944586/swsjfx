"""Check the five current PDFs, portable links, and project-owned data paths."""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from project_paths import ROOT, EVIDENCE, PUBLICATION, REGISTRY, REPORTS, REPORT_NAMES, manifest_path
from report_cover import TEAM


def markdown_links():
    paths = [ROOT / 'README.md', *(ROOT / 'docs').rglob('*.md')]
    links = 0
    for path in paths:
        text = path.read_text(encoding='utf-8-sig')
        for match in re.finditer(r'\]\((?:<([^>]+)>|([^\s()]+))\)', text):
            value = match[1] or match[2]
            target = unquote(value.split('#')[0])
            if target and not re.match(r'^([a-z]+:|//)', target, re.I):
                assert (path.parent / target).exists(), (path, target)
                links += 1
    return links


def reports(key):
    expected = {name + '.pdf' for name in REPORT_NAMES}
    assert {p.name for p in REPORTS.iterdir() if p.suffix.lower() in ('.pdf', '.docx', '.doc')} == expected
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    for name in REPORT_NAMES:
        assert f'(reports/{name}.pdf)' in readme
        with fitz.open(REPORTS / f'{name}.pdf') as pdf:
            cover = pdf[0].get_text(sort=True)
            assert key in cover, name
            compact = lambda text: re.sub(r'\s+', '', text)
            if '公开阅读版' in cover:
                assert not any(compact(v) in compact(cover) for row in TEAM for v in row), name
            elif TEAM:
                for row in TEAM:
                    assert compact(''.join(row)) in compact(cover), name
            assert all(p.get_text().strip() for p in pdf), name


def figures(registry, has_snapshot):
    for f in registry['figures']:
        for field in ('PDF', 'PNG', 'SVG', '源数据', '单栏PDF', '单栏PNG'):
            if field in f:
                path = Path(f[field])
                assert not path.is_absolute() and '..' not in path.parts
                assert path.stem == f['图号'], (f['图号'], path)
                if field == '源数据':
                    assert path.parts[:2] == ('data', 'figure-data'), path
                    if not has_snapshot:
                        continue
                assert (ROOT / path).is_file(), (f['图号'], path)
    for path in PUBLICATION.glob('*.tex'):
        text = path.read_text(encoding='utf-8')
        for ref in re.findall(r'\{(\.\./[^}]+\.pdf)\}', text):
            assert (path.parent / ref).is_file(), (path, ref)


def data_paths(check_local):
    total = 0
    for name, prefix in [('acquisition', 'data/raw/'), ('audit', 'data/warehouse/')]:
        manifest = ROOT / f'data/manifest/{name}.json'
        if not check_local and not manifest.is_file():
            continue
        rows = json.loads(manifest.read_text(encoding='utf-8'))
        for row in rows:
            if 'path' not in row:
                continue
            value = row['path']
            if row.get('status') == 'reused' and Path(value).is_absolute():
                if check_local:
                    assert manifest_path(value).is_file(), value
                continue
            assert value.startswith(prefix) and '..' not in Path(value).parts, value
            if check_local:
                file = manifest_path(value)
                assert file.is_file(), value
                if name == 'acquisition':
                    assert file.stat().st_size == row['bytes'], value
            total += 1
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-data', action='store_true')
    args = parser.parse_args()
    registry = json.loads((REGISTRY / 'figure-registry.json').read_text(encoding='utf-8'))
    key = registry['snapshot']
    research = EVIDENCE / 'research.json'
    if args.local_data or research.is_file():
        assert json.loads(research.read_text(encoding='utf-8'))['snapshot'] == key
    reports(key)
    figures(registry, research.is_file())
    links = markdown_links()
    paths = data_paths(args.local_data)
    print(f'PASS {key}: five current PDFs, {links} document links, figure paths, {paths} local manifest references')


if __name__ == '__main__':
    main()
