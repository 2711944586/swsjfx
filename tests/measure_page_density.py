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
            # Neutralize the shared background XObject in memory. Its texture
            # otherwise registers as continuous ink, even on an empty page.
            backgrounds = {}
            for page in list(doc)[1:-1]:
                for image in page.get_image_info(xrefs=True):
                    x0, y0, x1, y1 = image['bbox']
                    if image['xref'] and x1-x0 > .95*page.rect.width and y1-y0 > .95*page.rect.height:
                        backgrounds[image['xref']] = page.number
            for page_no in set(backgrounds.values()):
                page = doc[page_no]
                for xref, number in backgrounds.items():
                    if number == page_no:
                        page.delete_image(xref)
            toc = {page for level, _, page in doc.get_toc() if level == 1}
            for j, page in enumerate(doc, 1):
                if j in (1, len(doc)):
                    continue
                clip = fitz.Rect(51, 58, page.rect.width-51, page.rect.height-59)
                pix = page.get_pixmap(clip=clip, colorspace=fitz.csGRAY)
                lines = np.frombuffer(pix.samples_mv, dtype=np.uint8).reshape(pix.height,pix.width)
                occupied = np.flatnonzero((lines < 218).sum(axis=1) >= 3)
                gap = round(100*(pix.height-occupied[-1]-1)/pix.height) if len(occupied) else 100
                top = round(float(occupied[0])*100/pix.height) if len(occupied) else 100
                text = page.get_text(clip=clip).strip()
                rows.append([j,gap,len(text),text.splitlines()[:2],top,j in toc])
        report[f'{i:02}'] = rows
    return report


def summary(rows):
    return f'{len(rows)+2} pages, median {median(row[1] for row in rows):g}%, ≥35%: {sum(row[1]>=35 for row in rows)} pages' + (f', top ≥12%: {sum(row[4]>=12 for row in rows)}' if len(rows[0])>4 else '')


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
