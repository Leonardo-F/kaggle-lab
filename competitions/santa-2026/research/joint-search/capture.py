"""Project a fixed subset of signed, completed records to a replayable CSV.

The source .work stays intact. A clean reproduction may run the original job
in full, then read the exact same ID set. Never resume with changed hashes.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import run
from choose import rows
from plan import commands, domain, load


def records(out, spec, hashes):
    source = spec["source"]
    original = load()[source]
    if (original["tool"] not in ("refine", "bands", "reconnect")
            or original.get("inputs", []) != spec.get("inputs", []) or "take" in original):
        raise ValueError(f"unexpected source for {spec['name']}")
    inputs = domain(original, out)
    full = rows(inputs)
    selected = rows(domain(spec, out))
    if any(full.get(k) != row for k, row in selected.items()):
        raise ValueError("view is not a subset of source puzzles")
    # Reconstruct run.py's full-domain fingerprint; only the export is a subset.
    deps = ["verify.py", "algorithms/common.py", "algorithms/cone_graph.py",
            "algorithms/optimizer_inputs.py", "algorithms/construct.py"]
    binary = out / "tools" / original["tool"]
    fingerprint = dict(puzzles=run.sha(inputs), inputs=hashes, binary=run.sha(binary),
                       seed=original["seed"], params=list(map(str, original["params"])),
                       selected=run.digest(sorted(full)), count=len(full), runner=run.sha(run.__file__),
                       modules={Path(v).name: run.sha(run.ROOT / "src" / v) for v in deps},
                       python=sys.version)
    stamp = run.digest(fingerprint)
    programs, tags = {}, {}
    with (out / (source + ".work")).open() as fp:
        for raw in fp:
            if not raw.endswith("\n"):
                break
            tag, record = json.loads(raw)
            k, program, _ = record
            if k not in selected:
                continue
            if k in programs or tag != run.digest([stamp, record]):
                raise ValueError(f"{source}/{k}: corrupt record or incompatible environment")
            tags[k] = tag
            programs[k] = program
    if selected.keys() != programs.keys():
        raise ValueError(f"{source}: incomplete view")
    meta = dict(source=original, fingerprint_sha256=stamp,
                runner_sha256=fingerprint["runner"], binary_sha256=fingerprint["binary"],
                record_tags_sha256=run.digest(tags), count=len(programs))
    return {k: programs[k] for k in selected}, meta


def export(out, name):
    stages = load()
    spec = stages[name]
    if spec["tool"] != "capture":
        raise ValueError("expected a capture stage")
    source = spec["source"]
    if not (out / (source + ".work")).exists():
        for cmd in commands(stages, source, out):
            subprocess.run([sys.executable, *map(str, cmd[1:])], check=True)
    hashes = [run.sha(out / (p + ".csv")) for p in spec.get("inputs", [])]
    programs, execution = records(out, spec, hashes)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        answer = Path(temp) / "out.csv"
        report = Path(temp) / "out.json"
        with answer.open("x", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(["id", "program"])
            writer.writerows((k, run.encode(p)) for k, p in programs.items())
        replay = run.verify(domain(spec, out), answer)
        report.write_text(run.encode(dict(validation=replay, execution=execution)) + "\n")
        os.link(answer, out / (name + ".csv"))
        os.link(report, out / (name + ".json"))
        print(run.encode(replay))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("name")
    args = parser.parse_args()
    export(args.out, args.name)
