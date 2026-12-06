"""Measure bottom whitespace inside the A4 body, excluding the cover and folio."""
import argparse
import json
from pathlib import Path
from statistics import median

import fitz
import numpy as np


def measure(paths):
    report = {}
    for i, path in enumerate(paths, 1):
        rows = []
        with fitz.open(path) as doc:
            for j, page in enumerate(doc, 1):
                if j == 1:
                    continue
                clip = fitz.Rect(50,45,545,769)
                pix = page.get_pixmap(clip=clip, colorspace=fitz.csGRAY)
                lines = np.frombuffer(pix.samples_mv, dtype=np.uint8).reshape(pix.height,pix.width)
                ink = np.flatnonzero(lines.min(axis=1)<220)
                gap = round(100*(pix.height-ink[-1]-1)/pix.height) if len(ink) else 100
                text = page.get_text().strip()
                rows.append([j,gap,len(text),text.splitlines()[:2]])
        report[f'{i:02}'] = rows
    return report


def summary(rows):
    return f'{len(rows)+1} pages, median {median(row[1] for row in rows):g}%, ≥35%: {sum(row[1]>=35 for row in rows)} pages'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path,nargs='?',default=Path('reports'))
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    baselines = json.loads(args.baseline.read_text(encoding='utf-8')) if args.baseline else {}
    report = measure(p for p in sorted(args.directory.glob('[0-9][0-9]*.pdf')) if p.name[:2] in ('01','02','03','04','05'))
    if len(report)!=5:
        parser.error('expected five edition PDFs')
    for n, rows in report.items():
        before = summary(baselines[n])+' -> ' if n in baselines else ''
        print(n,before+summary(rows))
    if args.output:
        args.output.write_text(json.dumps(report,ensure_ascii=False),encoding='utf-8')


if __name__ == '__main__':
    main()
