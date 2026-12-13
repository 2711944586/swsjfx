"""Load the dashboard inputs from a single verified aggregate snapshot."""

import json

import pandas as pd

from project_paths import EVIDENCE


def load(*, include_top_airports=False):
    data = json.loads((EVIDENCE / 'research.json').read_text(encoding='utf-8'))
    snapshot = data['snapshot']

    def read(name, *, required=True):
        path = EVIDENCE / f'{name}.json'
        if not required and not path.exists():
            return {}
        result = json.loads(path.read_text(encoding='utf-8'))
        if result['snapshot'] != snapshot:
            raise ValueError(f'{name} does not match research snapshot {snapshot}')
        return result

    opsnet = read('opsnet')
    if opsnet['status'] != 'passed':
        raise ValueError('Incomplete OPSNET snapshot')
    audit = [r for r in data['audit'] if r['status'] == 'passed']
    legacy = data['legacy']
    result = {
        'snapshot': snapshot,
        'target': len(data['target_months']),
        'catalogue': sum(z['source'] == 'reporting' for z in data['catalogue']),
        'missing_index': len(data['catalogue_missing']),
        'audit': audit,
        'flight_count': sum(r['records'] for r in audit),
        'legacy': legacy,
        'archive_count': sum(r['records'] for r in audit + legacy['coverage']),
        'q1': data['q1'],
        'q3': data['q3'],
        'turns': read('turns'),
        't100': read('t100', required=False),
        'marketing': read('marketing', required=False),
        'faa': read('faa'),
        'opsnet': opsnet,
        'ai_review': read('ai-review', required=False),
    }
    if include_top_airports:
        records = pd.DataFrame(data['q1']['airports'])
        ranks = records.groupby('airport').sum(numeric_only=True).reset_index().nlargest(12, 'minutes')
        ranks['rate'] = 100 * ranks.late / ranks.arrivals
        result['tops'] = ranks.to_dict('records')
    return result
