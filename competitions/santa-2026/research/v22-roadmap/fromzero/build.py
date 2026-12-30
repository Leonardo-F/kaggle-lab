#!/usr/bin/env python3
"""Build shadow constructor binaries that additionally dump legal attempt graphs.

Only the five pure constructors are patched; the search logic, RNG call order
and the old node-count winner are unchanged.  Outputs live under the
git-ignored experiments/v22-roadmap/fromzero/build directory.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / "src" / "algorithms" / "native"
OUT = ROOT / "experiments" / "v22-roadmap" / "fromzero" / "build"
FLAGS = ("-O3", "-std=c++17")
TOOLS = ("refine", "bands", "ladder", "latent", "cold")

PATCHES = {
    "refine.cpp": [
        ('#include "refine.hpp"', '#include "refine.hpp"\n#include "canddump.hpp"'),
        ('        if (!legal) { ++rejected; continue; }',
         '        if (!legal) { ++rejected; continue; }\n        canddump::dump(j, g);'),
    ],
    "bands.cpp": [
        ('#include "ladder.hpp"', '#include "ladder.hpp"\n#include "canddump.hpp"'),
        ('        if (ok && (best.empty() || g.size()<best.size())) {',
         '        if (ok) canddump::dump(j, g);\n        if (ok && (best.empty() || g.size()<best.size())) {'),
    ],
    "ladder.cpp": [
        ('#include "ladder.hpp"', '#include "ladder.hpp"\n#include "canddump.hpp"'),
        ('        if (!g.empty() && (best.empty() || g.size()<best.size())) {',
         '        if (!g.empty()) canddump::dump(j, g);\n        if (!g.empty() && (best.empty() || g.size()<best.size())) {'),
    ],
    "latent.cpp": [
        ('#include "beam.hpp"', '#include "beam.hpp"\n#include "canddump.hpp"'),
        ('        if (!g.empty() && (best.empty() || g.size() < best.size())) {',
         '        if (!g.empty()) canddump::dump(j, g);\n        if (!g.empty() && (best.empty() || g.size() < best.size())) {'),
    ],
    "cold.cpp": [
        ('#include "beam.hpp"', '#include "beam.hpp"\n#include "canddump.hpp"'),
        ('        if (best.empty() || graph.size() < best.size()) {',
         '        canddump::dump(j, graph);\n        if (best.empty() || graph.size() < best.size()) {'),
    ],
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shadow = OUT / "native"
    if shadow.exists():
        shutil.rmtree(shadow)
    shutil.copytree(NATIVE, shadow, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HERE / "canddump.hpp", shadow / "canddump.hpp")
    for name, replacements in PATCHES.items():
        path = shadow / name
        text = path.read_text()
        for old, new in replacements:
            assert text.count(old) == 1, (name, old, text.count(old))
            text = text.replace(old, new)
        path.write_text(text)
    compiler = shutil.which("clang++") or shutil.which("c++") or shutil.which("g++")
    if not compiler:
        raise SystemExit("no C++ compiler")
    for tool in TOOLS:
        out = OUT / tool
        cmd = [compiler, *FLAGS, "-o", str(out), str(shadow / (tool + ".cpp"))]
        subprocess.run(cmd, check=True)
        print("built", out)
    print("OUT", OUT)


if __name__ == "__main__":
    main()
