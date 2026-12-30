"""Rebuild v56 from 13 changed rows, or publish strictly shorter verified rows."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from verify import verify

PUZZLES = Path("data/puzzles.csv")
OFFICIAL = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
BASE = Path("submissions/joint-best-per-puzzle-score-131155.csv")
V56 = "cb7b4aba0556df8e5696ff20c935f6a4f96b7bc6ca3b795d80f072c72817481a"
RECEIPTS = Path("docs/reports/v58-input")
INITIAL = Path("experiments/v58-input/score-131139.csv")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def put(path, data):
    """Idempotent for identical output, never clobber an earlier experiment."""
    path = Path(path)
    if isinstance(data, str):
        data = data.encode()
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)


def rows(path, fields=("id", "program")):
    with Path(path).open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(fields):
            raise ValueError((path, reader.fieldnames))
        out = {}
        for r in reader:
            if r["id"] in out or None in r or None in r.values():
                raise ValueError((path, r["id"]))
            out[r["id"]] = r[fields[1]] if len(fields) == 2 else r
    return out


def as_csv(lines, header=("id", "program"), eol="\n"):
    stream = io.StringIO(newline="")
    w = csv.writer(stream, lineterminator=eol)
    w.writerow(header)
    w.writerows(lines)
    return stream.getvalue()


def dual(path, puzzles=PUZZLES):
    p = verify(puzzles, path)
    b = json.loads(subprocess.check_output(
        ["node", "research/joint-search/replay.cjs", puzzles, path]))
    if any(b[k] != v for k, v in p.items()) or p["validated"] != p["puzzles"]:
        raise ValueError((p, b))
    return p, b


def length(s):
    return len(json.loads(s))


def strict(base, source, delta, label):
    for pid, raw in delta.items():
        if length(raw) < length(base[pid]):
            base[pid] = raw
            source[pid] = label


def publish(directory, program, source, *, expected=None):
    """Issue paired receipts before exposing a new score. All baselines immutable."""
    directory = Path(directory)
    if sha(PUZZLES) != OFFICIAL or len(program) != 1000 or set(program) != set(source):
        raise ValueError("wrong puzzles or sources")
    score = sum(map(length, program.values()))
    data = as_csv(program.items(), eol="\r\n")
    with tempfile.TemporaryDirectory(dir="experiments") as tmp:
        check = Path(tmp) / "full.csv"
        check.write_bytes(data.encode())
        if expected and sha(check) != expected:
            raise ValueError("unexpected candidate hash")
        p, b = dual(check)
    if p["score"] != score or p["puzzles"] != 1000:
        raise ValueError(p)
    ledger = as_csv(((k, length(v), source[k], hashlib.sha256(v.encode()).hexdigest())
                     for k, v in program.items()), ("id", "steps", "source", "program_sha256"))
    put(directory / "sources.csv", ledger)
    for key, obj in (("python", p), ("bigint", b)):
        put(directory / f"{key}.json", json.dumps(obj, indent=2) + "\n")
    put(directory / f"score-{score}.csv", data)
    print(directory, score, p["submission_sha256"], flush=True)


def initial():
    if sha(BASE) != "9cdd97c62fdeed534ca7b377c1d7a0f3c282bd693b1287b4053324443024cd53":
        raise ValueError("wrong v49")
    program = rows(BASE)
    source = dict.fromkeys(program, "v49-131155")
    for version in ("v53", "v54", "v56"):
        strict(program, source, rows(RECEIPTS / f"{version}.delta.csv"), version)
    if len(program) != 1000 or sum(map(length, program.values())) != 131139:
        raise ValueError("incomplete v56")
    return program, source


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=INITIAL.parent)
    ap.add_argument("deltas", nargs="*", type=Path, help="paths to labelled delta CSVs")
    a = ap.parse_args()
    program, source = initial()
    for path in a.deltas:
        strict(program, source, rows(path), path.stem)
    publish(a.out, program, source, expected=None if a.deltas else V56)


if __name__ == "__main__":
    main()
