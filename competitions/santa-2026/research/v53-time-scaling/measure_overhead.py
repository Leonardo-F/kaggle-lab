"""测量 131,155 候选每题的 L（程序长度）、N（所需值 DAG 节点数）与 L-N（重算开销）。"""
import csv, json, sys, ast
from collections import Counter

puz = {}
with open('data/puzzles.csv') as f:
    for r in csv.DictReader(f):
        puz[r['id']] = (ast.literal_eval(r['starting_values']), ast.literal_eval(r['targets']), int(r['registers']))

rows = []
with open(sys.argv[1]) as f:
    for r in csv.DictReader(f):
        pid = r['id']; prog = json.loads(r['program'])
        start, targets, nreg = puz[pid]
        vals = list(start) + [0]*(nreg-len(start))
        recipe = {}  # value -> (a_val, b_val) for computed values (first computation)
        produced = set()
        for op, a, b, d in prog:
            x, y = vals[a], vals[b]
            if op == '+': v = x + y
            elif op == '-': v = x - y
            elif op == '*': v = x * y
            else:
                assert x % y == 0; v = x // y
            if v not in produced:
                produced.add(v)
                recipe[v] = (x, y)
            vals[d] = v
        startset = set(start)
        # needed closure
        need = set(); stack = [t for t in targets]
        while stack:
            v = stack.pop()
            if v in need or v in startset: continue
            need.add(v)
            x, y = recipe[v]
            stack.append(x); stack.append(y)
        N = len(need)
        rows.append((pid, len(prog), N, len(prog)-N, len(start), len(targets), sum(1 for t in targets if t in startset)))

rows.sort(key=lambda r: -r[3])
L = sum(r[1] for r in rows); N = sum(r[2] for r in rows)
print(f"puzzles={len(rows)} L={L} N={N} overhead=L-N={L-N}")
print(f"puzzles with overhead>0: {sum(1 for r in rows if r[3]>0)}")
c = Counter(r[3] for r in rows)
print("overhead distribution:", sorted(c.items()))
print("top 25 overhead:")
for r in rows[:25]: print(r)
json.dump(rows, open('research/v53-reschedule/overhead.json','w'))
