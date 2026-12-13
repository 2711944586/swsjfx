"""Index edition-pinned PDF pages without altering the source reports.

Usage: python -m src.course_pdf_index DIRECTORY --output web/edition/course-pdf-pages.json
DIRECTORY holds the four published PDFs and their publication manifest.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re

import fitz

from src.course_reports import SOURCE, WORK, split_caption
from src.research.report_charts import ADDITIONS, lab

# Two interactive figures use the canonical plate even though its legacy gallery
# record has no ref. The other supplementary views cite their topic, not a plate.
PLATES = {1: {"01-05": "D01", "01-09": "A06"}}
for key, (ident, _) in ADDITIONS.items():
    PLATES.setdefault(lab(key), {})[ident] = key
SECTIONS = {
    1: {"P02": "1.5", "A03": "1.5", "P40": "3.4"},
    2: {"P03": "1.3", "P21": "3.2"},
    3: {"P05": "1.6", "P06": "1.1", "P07": "1.4", "P09": "5.2", "P08": "2.3", "S01": "5.1", "P11": "2.6",
        "P15": "3.3", "P17": "3.3", "P18": "3.4", "P19": "3.2", "P20": "3.5", "S06": "3.2", "P44": "4.4"},
    4: {"P23": "1.3", "P25": "1.4", "P30": "2.6", "P31": "2.1", "P34": "4.1", "P35": "4.5", "P36": "4.3", "P37": "5.3", "M07": "4.5"},
}


def compact(text):
    return re.sub(r"\s+", "", text)


def index(directory):
    manifest_path = directory / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else None
    result = {}
    for number in range(1, 5):
        tag = f'{number:02}'
        data = (directory / f'{tag}.pdf').read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        metadata = manifest['reports'][str(number)] if manifest else None
        if metadata and (digest != metadata['sha256'] or digest != manifest['files'][metadata['path']]):
            raise ValueError(f'PDF {tag} does not match the publication manifest')
        source = json.loads((SOURCE / f'{tag}.json').read_text(encoding='utf-8'))
        targets = {}
        with fitz.open(stream=data, filetype='pdf') as pdf:
            if metadata and len(pdf) != metadata['pages']:
                raise ValueError(f'Published page count differs for PDF {tag}')
            pages = [compact(page.get_text()) for page in pdf]
            for figure in (row for row in source['body'] if row['kind'] == 'figure'):
                key = figure['ref'] or PLATES.get(number, {}).get(figure['id'])
                if not key:
                    raise ValueError(f"No interactive counterpart for {figure['id']}")
                captions = {compact(figure['number'] + title) for title in
                            (split_caption(figure['caption'])[0], figure['caption'].split('。')[0])}
                matches = [i for i, text in enumerate(pages, 1) if any(c in text for c in captions)]
                if len(matches) != 1 or key in targets:
                    raise ValueError(f'Cannot uniquely locate {tag}/{key}: {matches}')
                targets[key] = {'page': matches[0], 'figure': figure['number']}
            sections = {title.split()[0]: page for level, title, page in pdf.get_toc() if level == 2}
            for key, section in SECTIONS[number].items():
                if key in targets or section not in sections:
                    raise ValueError(f'Invalid topic reference {tag}/{key} → {section}')
                targets[key] = {'page': sections[section], 'section': section}
        result[str(number)] = {'sha256': digest, 'charts': targets}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=WORK / 'public')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = index(args.directory)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    exact = sum('figure' in target for volume in result.values() for target in volume['charts'].values())
    print(f'{exact} exact figure references; {sum(len(v["charts"]) for v in result.values()) - exact} related sections')


if __name__ == '__main__':
    main()
