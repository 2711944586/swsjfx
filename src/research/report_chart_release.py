"""Stage only additional interactive views over the byte-verified Pages release."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import re
from urllib.parse import quote
from urllib.request import urlopen

from src.course_pdf_index import index
from .common import ROOT, fingerprint
from .pages_release import ALLOWED_ASSETS, PACKAGE, WEB, checksum, encoded, git_blob
from .report_charts import ADDITIONS, SOURCE, add_to_catalog, final_destinations, lab

WORK = PACKAGE.parent / 'report-chart-release'
BUILD_SITE = WORK / 'workbench'
PREVIEW = WORK / 'pages'
MANIFEST = 'publication/manifest.json'
CATALOG = 'assets/catalog.js'
INDEX = 'assets/course-pdf-pages.js'
ROUTES = 'assets/course-routes.js'
FINAL_MAP = 'assets/final-plates.js'
PLOT_PATHS = {f'charts/{key}.js' for key in ADDITIONS}
# The previous report release records these reproducibility sources in its
# manifest. They are byte-verified and protected, not changed by this release.
BASELINE_SOURCES = {
    'src/course_release.py', 'src/research/edition.py', 'src/research/edition_narrative.py',
    'src/research/final_study.py', 'src/research/final_vectors.py', 'src/research/fixed_word.py',
    'docs/publication/editorial-study.tex', 'docs/publication/final-study/README.md',
    'tests/verify_final_study.py', 'docs/reproduce.md',
}
METADATA_PATHS = {'index.html', CATALOG, INDEX, ROUTES, FINAL_MAP}


def catalog(data):
    first, second = data.decode('utf-8').replace('\r\n', '\n').strip().split(';\nwindow.REPORT_FILES=')
    return json.loads(first.removeprefix('window.FLIGHT_EDITION=')), json.loads(second.removesuffix(';'))


def update_map(data, statement, apply):
    pattern = re.compile(rb'(?m)^' + re.escape(statement) + rb'(\{[^\r\n]*\});$')
    matches = list(pattern.finditer(data))
    if len(matches) != 1:
        raise ValueError(f'Cannot locate one generated map in {statement!r}')
    match = matches[0]
    value = json.loads(match[1])
    apply(value)
    return data[:match.start(1)] + encoded(value) + data[match.end(1):]


def snapshot_file(path, digest, release):
    if not (path in BASELINE_SOURCES or path in {'.nojekyll', 'index.html', 'workbench.html', 'course-reports.html'}
            or re.fullmatch(r'(?:assets/[a-zA-Z0-9_.-]+\.(?:js|css|jpg|webp|mp4|woff2|txt)|'
                            r'publication/0[1-5]\.pdf|charts/[PABSMED]\d{2}\.js|'
                            r'docs/publication/course-reports/(?:figures/\d\d-\d\d\.svg|covers/\d\d-(?:front|back)\.jpg)|'
                            r'reports/0[1-5]-[^/\\:]+\.(?:pdf|docx))', path)):
        raise ValueError(f'Unexpected publication path {path}')
    candidates = [PACKAGE / path]
    if re.fullmatch(r'publication/0[1-4]\.pdf', path):
        candidates.append(PACKAGE.parent / 'pages-citation-baseline' / path.split('/')[-1])
    for candidate in candidates:
        if candidate.is_file() and fingerprint(candidate) == digest:
            return candidate.read_bytes()
    with urlopen(WEB + quote(path) + '?release=' + release, timeout=50) as response:
        data = response.read()
    if checksum(data) != digest:
        raise ValueError(f'Live file differs from the baseline manifest: {path}')
    return data


def prepare():
    with urlopen(WEB + MANIFEST, timeout=20) as response:
        baseline = json.load(response)
    baseline_files = baseline['files']
    if baseline_files.keys() & PLOT_PATHS:
        raise ValueError('The candidate chart IDs already appear in the published manifest')
    if set(ALLOWED_ASSETS) - {p.removeprefix('assets/') for p in baseline_files}:
        raise ValueError('The published workbench is missing expected assets')

    def copy_public(pair):
        path, digest = pair
        data = snapshot_file(path, digest, baseline['release'])
        dest = PREVIEW / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return path, git_blob(data)

    with ThreadPoolExecutor(max_workers=4) as pool:
        protected = dict(pool.map(copy_public, baseline_files.items()))
    (PREVIEW / MANIFEST).write_bytes(encoded(baseline) + b'\n')

    def public(path):
        return (PREVIEW / path).read_bytes()

    for ident, _ in ADDITIONS.values():
        svg = SOURCE / 'figures' / f'{ident}.svg'
        if fingerprint(svg) != baseline_files[svg.relative_to(ROOT).as_posix()]:
            raise ValueError(f'Source SVG differs from published report plate {ident}')

    edition, reports = catalog(public(CATALOG))
    built, _ = catalog((BUILD_SITE / CATALOG).read_bytes())
    if built['snapshot'] != edition['snapshot'] or edition['snapshot'] != baseline['snapshot']:
        raise ValueError('Snapshot mismatch; stop the chart-only publication')
    if reports != baseline['reports'] or len(edition['charts']) != baseline['charts']:
        raise ValueError('The published chart catalog does not match the manifest')
    rows = [row for row in built['charts'] if row['id'] in ADDITIONS]
    if any(row['reports'] != [lab(row['id']), 5] for row in rows):
        raise ValueError('Verify the lab and final-report originals before publication')
    add_to_catalog(edition, rows, final_destinations(PREVIEW / reports['5']['path']))

    def lab_routes(mapping):
        for key, (ident, _) in ADDITIONS.items():
            routes = mapping[str(lab(key))]
            if key in routes:
                raise ValueError(f'Existing gallery route for {key}')
            routes[key] = ident

    def final_routes(mapping):
        if mapping.keys() & ADDITIONS.keys():
            raise ValueError('An existing final-study gallery route would change')
        mapping.update({key: ident for key, (ident, _) in ADDITIONS.items()})

    home = public('index.html')
    old_count = f'id="home-charts">{baseline["charts"]}<'.encode()
    new_count = f'id="home-charts">{len(edition["charts"])}<'.encode()
    if home.count(old_count) != 1:
        raise ValueError('Cannot update only the homepage chart count')
    pages = index(PREVIEW / 'publication')
    prior_index = json.loads(public(INDEX).strip().removeprefix(b'window.COURSE_PDF_INDEX=').removesuffix(b';'))
    stripped = deepcopy(pages)
    for key in ADDITIONS:
        del stripped[str(lab(key))]['charts'][key]
    if stripped != prior_index:
        raise ValueError('An existing report page reference would change')

    files = {
        'index.html': home.replace(old_count, new_count, 1),
        CATALOG: b'window.FLIGHT_EDITION=' + encoded(edition) + b';\nwindow.REPORT_FILES=' + encoded(reports) + b';\n',
        INDEX: b'window.COURSE_PDF_INDEX=' + encoded(pages) + b';\n\n',
        ROUTES: update_map(public(ROUTES), b'  const map = ', lab_routes),
        FINAL_MAP: update_map(public(FINAL_MAP), b'window.finalPlateIndex = ', final_routes),
    }
    for path in PLOT_PATHS:
        data = (BUILD_SITE / path).read_bytes()
        expected = f'window.registerChart("{path[7:-3]}",'.encode()
        if not data.startswith(expected) or any(x in data for x in (b'data/raw/', b'data/warehouse/')):
            raise ValueError(f'Invalid chart payload: {path}')
        files[path] = data
    if set(files) != METADATA_PATHS | PLOT_PATHS:
        raise ValueError('Unexpected path in chart-only publication')
    manifest = dict(snapshot=baseline['snapshot'], reports=reports, charts=len(edition['charts']),
                    files=dict(sorted({**baseline_files, **{p: checksum(v) for p, v in files.items()}}.items())))
    manifest['release'] = checksum(encoded(manifest))[:16]
    files[MANIFEST] = encoded(manifest) + b'\n'
    for path, data in files.items():
        (PREVIEW / path).write_bytes(data)
    print(f'Prepared {len(ADDITIONS)} report charts at {PREVIEW}, release {manifest["release"]}', flush=True)
    return files, manifest, baseline, protected
