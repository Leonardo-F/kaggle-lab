"""Print a shell script for explicit research targets, including their ancestors."""
import argparse
import json
from pathlib import Path
import shlex

HERE = Path(__file__).resolve().parent
D = Path("research/joint-search")
PUZZLES = Path("data/puzzles.csv")


def load():
    stages = {}
    for line in (HERE / "stages.jsonl").read_text().splitlines():
        item = json.loads(line)
        if item["name"] in stages or set(item.get("inputs", [])) - stages.keys():
            raise ValueError(f"check order or duplicate in {line}")
        stages[item["name"]] = item
    return stages


def dependencies(stages, targets):
    todo = set(targets)
    if not todo <= stages.keys():
        raise ValueError(f"unknown stages: {sorted(todo - stages.keys())}")
    for name, stage in reversed(stages.items()):
        if name in todo:
            todo.update(stage.get("inputs", ()))
    return {k: v for k, v in stages.items() if k in todo}


def domain(stage, out):
    return out / (stage["domain"] + ".csv") if "domain" in stage else PUZZLES


def commands(stages, name, out):
    spec = stages[name]
    tool = spec["tool"]
    if tool == "archive":
        return
    output = out / (name + ".csv")
    parents = spec.get("inputs", [])
    inputs = [out / (n + ".csv") for n in parents]
    puzzles = domain(spec, out)
    jobs = ["--jobs", spec.get("jobs", 4)]
    tools = out / "tools"
    params = spec.get("params", [])
    if tool in ("production", "optimize"):
        run = ["python", "-u", "src/graph_solver.py", puzzles]
        if tool == "production":
            run.extend(["--version", spec["version"]])
            if spec["version"] == "v14":
                run.extend(["--families", out / "fam.csv"])
        else:
            method, t, budget, seed = params
            run.extend(["--mode", "optimize", "--baseline", inputs[0], "--strategy", method,
                        "--trials", t, "--pair-budget", budget, "--seed", seed])
        yield run + jobs + ["--checkpoint", out / (name + ".db"), "--output", output]
        yield ["python", "src/verify.py", puzzles, output, "--report", output.with_suffix(".json")]
    elif tool == "capture":
        yield ["python", D / "capture.py", out, name]
    elif tool == "recover":
        parent = stages[parents[0]]
        yield ["python", "-u", D / "recover.py", puzzles, out / (parent["inputs"][0] + ".csv"),
               inputs[0], inputs[0].with_suffix(".db"), tools / "allocate", output,
               *parent["params"], *jobs]
    elif tool == "choose":
        run = ["python", D / "choose.py", puzzles, output]
        for parent, path in zip(parents, inputs):
            run.extend(["--source", domain(stages[parent], out), path])
        yield run
    else:
        run = ["python", "-u", D / "run.py", puzzles, output]
        for path in inputs:
            run.extend(["--input", path])
        run.extend(jobs)
        if "take" in spec:
            run.extend(["--take", spec["take"]])
        if tool != "select":
            run.extend(["--exe", tools / tool, "--seed", spec["seed"], "--params", *params])
        yield run


def script(targets, out):
    selected = dependencies(load(), targets)
    print("set -e")
    print("export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONHASHSEED=0")

    def line(args):
        print(shlex.join(map(str, args)))

    line(["python", "src/algorithms/native/build.py"])
    line(["python", D / "build.py", "--out", out / "tools"])
    line(["python", D / "inputs.py", PUZZLES, out] +
         ([] if "h142224" in selected else ["--puzzles-only"]))
    for name in selected:
        for cmd in commands(selected, name, out):
            line(cmd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("experiments/joint-repeat"))
    parser.add_argument("targets", nargs="+")
    args = parser.parse_args()
    script(args.targets, args.out)
