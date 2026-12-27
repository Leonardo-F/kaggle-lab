"""Build disjoint medium-length cohorts using only scores of the locked input."""
from __future__ import annotations
import json
from hashlib import sha256
from pathlib import Path
from archive import initial, put, length, RECEIPTS


def main():
    base, _ = initial()
    prior = json.loads((RECEIPTS / 'cohorts.json').read_text())
    excluded = set(prior['dev'] + prior['holdout'])
    group = json.loads(Path('src/algorithms/splits.json').read_text())
    ids = [k for k in base if 75 <= length(base[k]) < 150 and k not in excluded]
    ids.sort(key=lambda k: sha256(('medium-v60:'+k).encode()).digest())
    cohorts = {part: [k for k in ids if k in group[part]][:32] for part in ['dev', 'holdout']}
    used = set(cohorts['dev'] + cohorts['holdout'])
    cohorts['rest'] = [k for k in ids if k not in used]
    print({k:(len(v),sum(length(base[i]) for i in v)) for k,v in cohorts.items()})
    put('docs/reports/v60-medium/cohorts.json', json.dumps(cohorts,indent=2)+'\n')


if __name__ == '__main__':
    main()
