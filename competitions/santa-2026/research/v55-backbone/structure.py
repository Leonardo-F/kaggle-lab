"""诊断 131,151 候选的值 DAG：每个节点被多少个 target 需要（独占/共享），每 target 的独占锥大小与深度。"""
import csv, json, ast, sys
from collections import Counter
puz = {}
for r in csv.DictReader(open('data/puzzles.csv')):
    puz[r["id"]] = (ast.literal_eval(r["starting_values"]), ast.literal_eval(r["targets"]), int(r["registers"]))
tot = Counter(); excl_sizes = Counter(); depths = Counter(); per_puzzle = []
for r in csv.DictReader(open(sys.argv[1])):
    start, targets, nreg = puz[r["id"]]; startset = set(start)
    recipe = {}; vals = list(start) + [0] * (nreg - len(start)); produced = set(start)
    for op, a, b, d in json.loads(r['program']):
        x, y = vals[a], vals[b]
        v = x + y if op == '+' else x - y if op == '-' else x * y if op == '*' else x // y
        if v not in produced: produced.add(v); recipe[v] = (x, y)
        vals[d] = v
    use = Counter()
    for t in targets:
        if t in startset: continue
        seen = set(); st = [t]
        while st:
            v = st.pop()
            if v in seen or v in startset: continue
            seen.add(v); x, y = recipe[v]; st += [x, y]
        for v in seen: use[v] += 1
    # depth of each node
    depth = {}
    def dep(v):
        if v in depth: return depth[v]
        if v in startset: return 0
        x, y = recipe[v]; depth[v] = 1 + max(dep(x), dep(y)); return depth[v]
    n = len(use); c = Counter(min(use[v], 3) for v in use)
    tot['nodes'] += n; tot['excl'] += c[1]; tot['shared2'] += c[2]; tot['shared3+'] += c[3]
    for t in targets:
        if t in startset: continue
        seen = set(); st = [t]
        while st:
            v = st.pop()
            if v in seen or v in startset: continue
            seen.add(v); x, y = recipe[v]; st += [x, y]
        e = sum(1 for v in seen if use[v] == 1)
        excl_sizes[e] += 1; depths[dep(t)] += 1
    per_puzzle.append((r['id'], n, c[1], c[2], c[3], len(targets), dep(max(targets, key=dep))))
print("TOTAL", dict(tot), "excl frac", round(tot['excl']/tot['nodes'],3), "shared2", round(tot['shared2']/tot['nodes'],3), "shared3+", round(tot['shared3+']/tot['nodes'],3))
print("exclusive-cone size per target:", sorted(excl_sizes.items()))
print("target depth:", sorted(depths.items()))
json.dump(per_puzzle, open('research/v55-backbone/structure.json','w'))
