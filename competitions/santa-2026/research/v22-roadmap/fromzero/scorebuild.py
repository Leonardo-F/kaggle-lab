#!/usr/bin/env python3
"""Shadow build: beam.hpp dumps candidate (size, price) without behaviour change."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / "src" / "algorithms" / "native"
OUT = ROOT / "experiments" / "v22-roadmap" / "fromzero" / "scorebuild"
FLAGS = ("-O3", "-std=c++17")
TOOLS = ("refine", "bands", "ladder", "latent", "cold")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shadow = OUT / "native"
    if shadow.exists():
        shutil.rmtree(shadow)
    shutil.copytree(NATIVE, shadow, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HERE / "scoredump.hpp", shadow / "scoredump.hpp")
    p = shadow / "beam.hpp"
    s = p.read_text()
    assert s.count('#include "shelf.hpp"') == 1
    s = s.replace('#include "shelf.hpp"', '#include "shelf.hpp"\n#include "scoredump.hpp"\n#include <cstdio>')
    assert s.count('        double score = price(g) + rng.unit() * noise;') == 1
    s = s.replace('        double score = price(g) + rng.unit() * noise;',
                  '        scoredump::candidate((long long)g.size(), price(g));\n'
                  '        double score = price(g) + rng.unit() * noise;')
    assert s.count('        best = worst = 1e6;\n        Graph initial;') == 1
    s = s.replace('        best = worst = 1e6;\n        Graph initial;',
                  '        best = worst = 1e6;\n'
                  '        static int sd_call = 0; const int sd_id = ++sd_call;\n'
                  '        scoredump::begin(sd_id);\n'
                  '        Graph initial;')
    assert s.count('        return winner;\n    }\n};\n\nclass Builder') == 1
    s = s.replace('        return winner;\n    }\n};\n\nclass Builder',
                  '        scoredump::end(sd_id, (long long)winner.size(),\n'
                  '                       winner.empty() ? 0.0 : price(winner));\n'
                  '        return winner;\n    }\n};\n\nclass Builder')
    p.write_text(s)
    compiler = shutil.which("clang++") or shutil.which("c++") or shutil.which("g++")
    for tool in TOOLS:
        out = OUT / tool
        subprocess.run([compiler, *FLAGS, "-o", str(out), str(shadow / (tool + ".cpp"))], check=True)
        print("built", out)


if __name__ == "__main__":
    main()
