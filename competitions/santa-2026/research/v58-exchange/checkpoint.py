"""Record a completed trial and all improvements against the frozen parent."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from archive import (initial, dual, put, publish, sha, rows, length, as_csv,
                     strict, OFFICIAL, V56, PUZZLES)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("label")
    p.add_argument("trial", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("previous", nargs="*", type=Path)
    args = p.parse_args()
    d, out, label = args.trial, args.report, args.label
    run = json.loads((d/"run.json").read_text())
    result = json.loads((d/"summary.json").read_text())
    if run["puzzles_sha256"] != OFFICIAL or sha(PUZZLES)!=OFFICIAL:
        raise ValueError("wrong puzzles")
    py, js = dual(d/"output.csv", d/"puzzles.csv")
    if py != result["python"] or js != result["bigint"]:
        raise ValueError("trial receipt changed")
    for name in ("run.json","summary.json","ledger.csv"):
        put(out / f"{label}-{name}", (d/name).read_bytes())
    prog, source = initial()
    for path in args.previous:
        strict(prog,source,rows(path),path.stem)
    candidates = rows(d/"output.csv")
    if candidates.keys()!=set(run["ids"]):
        raise ValueError("trial ids changed")
    delta = {k:v for k,v in candidates.items() if length(v)<length(prog[k])}
    print(label, [(k,length(prog[k]),length(v)) for k,v in delta.items()])
    if not delta:
        return
    strict(prog,source,delta,label)
    score = sum(map(length,prog.values()))
    full = Path("experiments") / f"{label}-{score}"
    publish(full,prog,source)
    put(out / f"{label}.csv", as_csv(delta.items()))
    for f in ("python.json","bigint.json","sources.csv"):
        put(out / f"{score}-{f}",(full/f).read_bytes())


if __name__ == "__main__":
    main()
