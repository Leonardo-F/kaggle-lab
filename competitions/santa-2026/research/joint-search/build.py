"""Build the optional search tools separately from the frozen production kernels."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parents[1] / "experiments" / "joint-native"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(path):
    found = {path}
    for dep in re.findall(r'^#include "([^"]+)"', path.read_text(), re.M):
        found.update(sources(path.parent / dep))
    return found


def build(folder, name, compiler, flags):
    src = HERE / (name + ".cpp")
    recipe = {"compiler": compiler,
              "version": subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
              "flags": flags, "sources": {p.name: sha(p) for p in sorted(sources(src))}}
    binary = folder / name
    manifest = folder / (name + ".json")
    if binary.exists() and manifest.exists():
        if json.loads(manifest.read_text()) == dict(recipe, sha256=sha(binary)):
            return binary
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        subprocess.run([compiler, *flags, str(src), "-o", str(tmp / name)], check=True)
        (tmp / "manifest").write_text(json.dumps(dict(recipe, sha256=sha(tmp / name)),
                                                  indent=2, sort_keys=True) + "\n")
        os.replace(tmp / name, binary)
        os.replace(tmp / "manifest", manifest)
    return binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--cxx", default=os.environ.get("SANTA_CXX") or "clang++")
    parser.add_argument("--sanitize", action="store_true")
    parser.add_argument("kernels", nargs="*")
    args = parser.parse_args()
    compiler = shutil.which(args.cxx)
    if compiler is None:
        parser.error(f"compiler not found: {args.cxx}")
    flags = ["-O3", "-std=c++17"]
    if args.sanitize:
        flags = ["-O1", "-g", "-std=c++17", "-fsanitize=address,undefined",
                 "-fno-omit-frame-pointer", "-fno-sanitize-recover=all"]
    args.out.mkdir(parents=True, exist_ok=True)
    names = {p.stem for p in HERE.glob("*.cpp")}
    for name in args.kernels or sorted(names):
        if name not in names:
            parser.error(f"unknown kernel {name}")
        binary = build(args.out, name, compiler, flags)
        print(name, sha(binary), flush=True)


if __name__ == "__main__":
    main()
