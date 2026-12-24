"""Build the Apache-2.0 v21.6 optimizer into experiments/v21-tools/."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SANTA = HERE.parents[1]
TOOLS = SANTA / "experiments" / "v21-tools"


def compiler():
    requested = os.environ.get("SANTA_CXX")
    found = requested or shutil.which("g++") or shutil.which("c++")
    if not found:
        raise SystemExit("no C++ compiler found (set SANTA_CXX)")
    return found


def run(cmd):
    print(" ".join(map(str, cmd)), flush=True)
    subprocess.run(list(map(str, cmd)), check=True)


def main():
    TOOLS.mkdir(parents=True, exist_ok=True)
    cxx = compiler()
    library = TOOLS / "libreg_compiler.so"
    binary = TOOLS / "v21_triwalk_pro"
    run([cxx, "-O3", "-std=c++17", "-fPIC", "-shared", HERE / "reg_compiler.cpp", "-o", library])
    run([cxx, "-O3", "-std=c++20", HERE / "v21_triwalk_pro.cpp",
         "-L", TOOLS, "-lreg_compiler", "-Wl,-rpath,@loader_path", "-o", binary])
    print(f"built {binary}")


if __name__ == "__main__":
    main()
