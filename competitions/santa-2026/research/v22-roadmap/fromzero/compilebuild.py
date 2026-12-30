#!/usr/bin/env python3
"""Shadow build implementing the two-stage compiled-length constructor choice.

Stage 1 is the unchanged price-based ``consider`` scoring (same RNG, same
pruning).  ``consider`` additionally remembers the cheapest graph for each
node count.  After a target's plan is chosen, a second stage compares the
remembered candidates and picks the smallest node count whose old price is no
higher than the old winner's price (ties keep the old winner).  Only the
constructor binaries are shadowed; the graph optimizers stay production.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / "src" / "algorithms" / "native"
OUT = ROOT / "experiments" / "v22-roadmap" / "fromzero" / "compilebuild"
FLAGS = ("-O3", "-std=c++17")
TOOLS = ("refine", "bands", "ladder", "latent", "cold")

STORE = r'''
    std::map<size_t, std::pair<double, Graph>> by_size;
    void remember(const Graph& g, double p) {
        auto it = by_size.find(g.size());
        if (it == by_size.end() || p < it->second.first)
            by_size[g.size()] = std::make_pair(p, g);
    }
'''
CHOICE = r'''
    Graph compiled_choice(const Graph& old) {
        if (old.empty() || by_size.empty()) return old;
        double cap = price(old) + 1e-9;
        for (const auto& kv : by_size) {
            if (kv.first >= old.size()) break;
            if (kv.second.first <= cap) return kv.second.second;
        }
        return old;
    }
'''

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shadow = OUT / "native"
    if shadow.exists():
        shutil.rmtree(shadow)
    shutil.copytree(NATIVE, shadow, ignore=shutil.ignore_patterns("__pycache__"))
    p = shadow / "beam.hpp"
    s = p.read_text()
    assert s.count('#include "shelf.hpp"') == 1
    s = s.replace('#include "shelf.hpp"', '#include "shelf.hpp"\n#include <map>')
    assert s.count('    double price(const Graph& g) const {') == 1
    s = s.replace('    double price(const Graph& g) const {', STORE + '\n    double price(const Graph& g) const {')
    assert s.count('        double score = price(g) + rng.unit() * noise;') == 1
    s = s.replace('        double score = price(g) + rng.unit() * noise;',
                  '        double pscore = price(g);\n'
                  '        remember(g, pscore);\n'
                  '        double score = pscore + rng.unit() * noise;')
    assert s.count('public:\n    InverseBeam(const Shelf& dic, const vector<double>& charge, Random& random,') == 1
    s = s.replace('public:\n    InverseBeam(const Shelf& dic, const vector<double>& charge, Random& random,',
                  'public:' + CHOICE + '\n    InverseBeam(const Shelf& dic, const vector<double>& charge, Random& random,')
    assert s.count('    Graph solve(I x) {\n        target = x;') == 1
    s = s.replace('    Graph solve(I x) {\n        target = x;',
                  '    Graph solve(I x) {\n        target = x;\n        by_size.clear();')
    assert s.count('                Graph plan = engine.solve(t);\n                if (plan.empty()) continue;') == 1
    s = s.replace('                Graph plan = engine.solve(t);\n                if (plan.empty()) continue;',
                  '                Graph plan = engine.solve(t);\n                if (plan.empty()) continue;\n'
                  '                plan = engine.compiled_choice(plan);')
    p.write_text(s)
    r = shadow / "refine.hpp"
    t = r.read_text()
    old = '                Graph g=engine.solve(t);\n                if (g.size()>=4 && span) g=Refine(engine,span).improve(mode);\n                if (g.empty()) continue;'
    assert t.count(old) == 1
    t = t.replace(old, old + '\n                g=engine.compiled_choice(g);')
    r.write_text(t)
    compiler = shutil.which("clang++") or shutil.which("c++") or shutil.which("g++")
    for tool in TOOLS:
        out = OUT / tool
        subprocess.run([compiler, *FLAGS, "-o", str(out), str(shadow / (tool + ".cpp"))], check=True)
        print("built", out)


if __name__ == "__main__":
    main()
