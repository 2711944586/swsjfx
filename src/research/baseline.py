"""Count original figures in the delivered PDFs, not in the asset directory."""

import hashlib
import re
import subprocess

import fitz

from src.project_paths import REPORT_NAMES, ROOT
from .common import AUDIT, dump

BASELINE_COMMIT = 'b9632a6820768c848d24b9be14d671d76ee4ff1d'


def baseline_blob(path):
    return subprocess.check_output(['git', 'cat-file', 'blob', f'{BASELINE_COMMIT}:{path}'], cwd=ROOT)

FID = re.compile(r'[FG]\d{2}')
# Tables with additional dimensions, counts, or intervals that are not in the plot as rendered.
READOUT = {'F14': '共同组数', 'F23': '同机边', 'F26': '训练场景月', 'F29': 'Brier',
           'F32': '平均覆盖', 'F33': '配对月数', 'F40': '使用比例', 'F46': '支持量'}


def main():
    originals, measurements, form_only, tables = [], {}, [], {}
    for report_number, name in enumerate(REPORT_NAMES, 1):
        path = f'reports/{name}.pdf'
        item = baseline_blob(path)
        with fitz.open(stream=item, filetype='pdf') as pdf:
            originals.append({'report': name, 'git_path': path, 'sha256': hashlib.sha256(item).hexdigest(), 'pages': len(pdf)})
            for i, page in enumerate(pdf, 1):
                text = page.get_text()
                if report_number == 5:
                    ids = [line.strip() for line in text.splitlines()[:8] if FID.fullmatch(line.strip())]
                else:
                    # Restrict to the caption and require an embedded figure on that page.
                    ids = re.findall(r'(?m)^([FG]\d{2})\s{2,}', text) if page.get_images() else []
                    if not ids and page.get_images():
                        ids = re.findall(r'(?m)^([FG]\d{2})\s+(?=[一-龥])', page.get_text(sort=True))
                for fid in set(ids):
                    loc = {'report': report_number, 'page': i}
                    if fid == 'F47' or fid == 'F25':
                        form_only.append(loc | {'id': fid, 'reason': 'status notice' if fid == 'F47' else 'feature-timing schematic, not an observed result'})
                        continue
                    if not (page.get_xobjects() or page.get_images()):
                        raise ValueError(f'Caption has no embedded visual: {name} p.{i} {fid}')
                    measurements.setdefault(fid, []).append(loc)
                    if report_number == 5 and fid in READOUT and READOUT[fid] in re.sub(r'\s+', '', text):
                        tables[f'T-{fid}'] = loc | {'additional_field': READOUT[fid]}
    if sum(loc['report'] < 5 for locations in measurements.values() for loc in locations) != 8:
        raise ValueError('Expected to locate both visual captions on each of the four unchanged original short reports.')
    if len(tables) != len(READOUT):
        raise ValueError(f'Missing original results tables: {READOUT.keys() - {t[2:] for t in tables}}')
    n = len(measurements) + len(tables)
    dump(AUDIT / 'figure-baseline.json', {
        'policy': 'One count per empirical figure ID across five original PDFs (same ID in labs, print variants or Word not duplicated). Separately count results tables with additional detail. No credit for identity/cover tables, process schematics, or no-data cards.',
        'git_commit': BASELINE_COMMIT, 'originals': originals, 'empirical_figures': measurements, 'additional_results_tables': tables, 'excluded': form_only,
        'empirical_figure_count': len(measurements), 'results_table_count': len(tables), 'n0': n, 'target': 5*n,
    })
    print(f'N0={n} ({len(measurements)} empirical graphics + {len(tables)} substantive tables); 5N0={5*n}')


if __name__ == '__main__':
    main()
