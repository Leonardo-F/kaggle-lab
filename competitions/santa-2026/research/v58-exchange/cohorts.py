"""Freeze two disjoint cohorts from v56, using only the parent graph and official ids."""
from collections import Counter
from hashlib import sha256
import json
import csv

from archive import PUZZLES, RECEIPTS, initial, put
from algorithms.cone_graph import graph


def sizes(row, raw):
    s = json.loads(row['starting_values'])
    t = set(json.loads(row['targets']))
    q = s, t, int(row['value_limit']), int(row['registers'])
    program = json.loads(raw)
    g, _ = graph(q, program)
    if len(g) != len(program):
        raise ValueError('baseline recomputes a value')
    uses = Counter(v for _, x, y in g.values() for v in {x, y})
    uses.update(t)

    def count(root):
        stack = [root]
        deleted = Counter()
        total = 0
        while stack:
            v = stack.pop()
            total += 1
            for p in set(g[v][1:]):
                deleted[p] += 1
                if p in g and deleted[p] == uses[p]:
                    stack.append(p)
        return total

    return q[2].bit_length(), len(program), [count(x) for x in t if x in g]


def main():
    splits = json.load(open("src/algorithms/splits.json"))
    base, _ = initial()
    stats = {r['id']: sizes(r, base[r['id']]) for r in csv.DictReader(PUZZLES.open())}
    print("60-64 bits, cone 7-8", sum(7 <= c <= 8 for b, _, cs in stats.values()
                                     if 60 <= b < 65 for c in cs))
    eligible = [k for k, (b, n, cs) in stats.items() if n >= 120 and max(cs) >= 4]
    cohorts = {}
    for split in ('dev', 'holdout'):
        ids = set(splits[split]) & set(eligible)
        selected = []
        for band in (4, 5, 6):
            group = [k for k in ids if stats[k][0] // 10 == band]
            group.sort(key=lambda k: (-max(stats[k][2]), sha256(k.encode()).digest()))
            selected.extend(group[:8])
        cohorts[split] = selected
    used = set(cohorts['dev']) | set(cohorts['holdout'])
    cohorts['rest'] = sorted(set(eligible) - used)
    print({k: (len(v), sum(stats[i][1] for i in v)) for k, v in cohorts.items()})
    put(RECEIPTS / "cohorts.json", json.dumps(cohorts, indent=2) + '\n')


if __name__ == "__main__":
    main()
