#!/usr/bin/env python3
"""V19 from-zero chain with an optional compiled-length constructor choice.

The instrumented constructor binaries dump every legal attempt graph.  Arm A
keeps the old behaviour (choose by graph node count, first wins ties).  Arm B
chooses the same candidate batch by the length of the program produced by the
existing scheduler (`schedule` over the existing q and first-definition
order), after a full replay check.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
import sys

sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay, unpack  # noqa: E402
from algorithms.cone_graph import graph as value_graph, schedule  # noqa: E402
from algorithms.construct import parse_graph, synthesis_data  # noqa: E402
from algorithms.raw_v18 import RAW_CONFIG, child_seed, propose_hubs, stratum  # noqa: E402
from algorithms.staged_v19 import FINAL_STAGES, STAGES, _matches  # noqa: E402

BUILD = ROOT / "experiments/v22-roadmap/fromzero/build"
DUMP_DIR = ROOT / "experiments/v22-roadmap/fromzero/dumps"
DUMP_DIR.mkdir(parents=True, exist_ok=True)
TIMEOUT = 1800


def parse_dump(path):
    """Parse @cand lines -> list of {attempt, size, steps, graph, order}."""
    out = []
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        if not line.startswith("@cand "):
            continue
        tok = line.split()
        attempt, n = int(tok[1]), int(tok[2])
        vals = tok[3:]
        assert len(vals) == 4 * n, (len(vals), n)
        steps = [(int(vals[i]), vals[i + 1], int(vals[i + 2]), int(vals[i + 3]))
                 for i in range(0, 4 * n, 4)]
        graph = {v: (op, a, b) for v, op, a, b in steps}
        order = {v: i for i, (v, _, _, _) in enumerate(steps)}
        out.append(dict(attempt=attempt, size=n, steps=steps, graph=graph, order=order))
    return out


def request(row, tool, seed, params, current=None, reads_input=False):
    """Run one instrumented constructor; return (stdout_graph, candidates)."""
    q = unpack(row)
    before = value_graph(q, current)[0] if reads_input else {}
    cmd = [str(BUILD / tool), str(child_seed(row["id"], seed)), str(q[3]),
           *map(str, params)]
    fd, dump = tempfile.mkstemp(prefix="cand-", suffix=".txt", dir=str(DUMP_DIR))
    os.close(fd)
    env = dict(os.environ)
    env["SANTA_CAND_DUMP"] = dump
    try:
        proc = subprocess.run(cmd, input=synthesis_data(row, before), text=True,
                              capture_output=True, timeout=TIMEOUT, env=env)
    finally:
        # keep the dump only if the caller asks (parsing below happens first)
        pass
    if proc.returncode:
        try:
            os.unlink(dump)
        except OSError:
            pass
        raise RuntimeError(f"{tool}: {proc.stderr[-500:]}")
    old = parse_graph(proc.stdout) if proc.stdout.strip() else {}
    cands = parse_dump(dump)
    try:
        os.unlink(dump)
    except OSError:
        pass
    return old, cands, proc.stderr


def compiled_choice(q, replay_row, cands, old):
    """Return (program, info) choosing the shortest compiled candidate.

    info records the old winner (min node count, first wins) and the compiled
    lengths, so the caller can audit the ranking difference.
    """
    info = dict(n=len(cands), sizes=[c["size"] for c in cands])
    if not cands:
        info.update(old_idx=None, best_idx=None, old_compiled=None, best_compiled=None)
        return None, info
    old_idx = min(range(len(cands)), key=lambda i: (cands[i]["size"], i))
    info["old_idx"] = old_idx
    prog = None
    lens = []
    for i, c in enumerate(cands):
        p = schedule(q, c["graph"], c["order"])
        if p is not None:
            try:
                replay(replay_row, p)
            except Exception:
                p = None
        lens.append(len(p) if p is not None else None)
    info["compiled"] = lens
    info["old_compiled"] = lens[old_idx]
    best = None
    for i, ln in enumerate(lens):
        if ln is None:
            continue
        if best is None or ln < best[1]:
            best = (i, ln)
    info["best_idx"] = best[0] if best else None
    info["best_compiled"] = best[1] if best else None
    if best is not None:
        prog = schedule(q, cands[best[0]]["graph"], cands[best[0]]["order"])
    return prog, info


def _old_choice(q, cands):
    """Arm-A choice: smallest node count, first wins (what the C++ did)."""
    if not cands:
        return None
    i = min(range(len(cands)), key=lambda k: (cands[k]["size"], k))
    return schedule(q, cands[i]["graph"], cands[i]["order"])


class Recorder:
    def __init__(self):
        self.events = []

    def add(self, stage, info, **extra):
        e = dict(stage=stage, **extra, **info)
        self.events.append(e)

    def summary(self):
        inv = 0
        saves = 0
        changed = 0
        for e in self.events:
            if e.get("old_compiled") is None or e.get("best_compiled") is None:
                continue
            if e["best_compiled"] < e["old_compiled"]:
                inv += 1
                saves += e["old_compiled"] - e["best_compiled"]
                if e["best_idx"] != e["old_idx"]:
                    changed += 1
        return dict(events=len(self.events), inversions=inv, saved_steps=saves,
                    different_candidate=changed)


def _select_constructor(row, tool, seed, params, q, replay_row, arm, recorder, stage):
    old, cands, _ = request(row, tool, seed, params, None, False)
    if arm == "B":
        prog, info = compiled_choice(q, replay_row, cands, old)
    else:
        prog = _old_choice(q, cands)
        info = dict(n=len(cands), sizes=[c["size"] for c in cands])
        if cands:
            old_idx = min(range(len(cands)), key=lambda i: (cands[i]["size"], i))
            info["old_idx"] = old_idx
            info["compiled"] = [len(schedule(q, c["graph"], c["order"]) or [])
                                for c in cands]
            info["old_compiled"] = info["compiled"][old_idx]
            info["best_idx"] = min(range(len(cands)), key=lambda i: info["compiled"][i])
            info["best_compiled"] = info["compiled"][info["best_idx"]]
        else:
            info.update(old_idx=None, best_idx=None, old_compiled=None, best_compiled=None)
    if recorder is not None:
        recorder.add(stage, info, tool=tool)
    return prog


def v18_base(row, arm, recorder=None):
    cfg = RAW_CONFIG[stratum(row)]
    q = unpack(row)
    program = _select_constructor(row, cfg["tool"], cfg["seed"], cfg["params"], q, row,
                                  arm, recorder, "v18raw")
    programs = {"raw": program}
    usable = propose_hubs(row)
    configs = [("hub1", usable[:1])] if usable else []
    if len(usable) >= 2:
        configs.append(("hub12", usable[:2]))
    for name, hubs in configs:
        context = dict(row)
        context["targets"] = json.dumps(sorted(set(json.loads(row["targets"])) | set(hubs)))
        qc = unpack(context)
        prog = _select_constructor(context, cfg["tool"], cfg["seed"], cfg["params"], qc,
                                   row, arm, recorder, "v18" + name)
        if prog is None:
            continue
        programs[name] = prog
    return min(programs.values(), key=len)


def _invoke_optimizer(row, tool, seed, params, current):
    """Unchanged V19 graph-optimizer invocation (reads the current graph)."""
    q = unpack(row)
    before = value_graph(q, current)[0]
    cmd = [str(BUILD.parent / "native-source-placeholder")]  # replaced below
    # use the production binary directory for optimizers (not instrumented)
    from algorithms.native.build import BUILD_DIR
    cmd = [str((BUILD_DIR / tool).resolve()), str(child_seed(row["id"], seed)),
           str(q[3]), *map(str, params)]
    result = subprocess.run(cmd, input=synthesis_data(row, before), text=True,
                            capture_output=True, timeout=TIMEOUT)
    if result.returncode:
        raise RuntimeError(f"{tool}: {result.stderr[-500:]}")
    proposal = parse_graph(result.stdout)
    if not proposal:
        return None
    program = schedule(q, proposal, {value: index for index, value in enumerate(proposal)})
    if program is None:
        raise ValueError(f"{tool}: unschedulable candidate graph for {row['id']}")
    replay(row, program)
    return program


def search_v19(row, arm="A", recorder=None):
    current = v18_base(row, arm, recorder)
    for name, tool, seed, params, domain, reads_input in STAGES:
        if not _matches(domain, row):
            continue
        q = unpack(row)
        if reads_input:
            candidate = _invoke_optimizer(row, tool, seed, params, current)
        else:
            candidate = _select_constructor(row, tool, seed, params, q, row, arm,
                                            recorder, name)
        if candidate is not None and len(candidate) < len(current):
            current = candidate
    finals = []
    for name, tool, seed, params in FINAL_STAGES:
        candidate = _invoke_optimizer(row, tool, seed, params, current)
        if candidate is not None and len(candidate) < len(current):
            finals.append(candidate)
    for candidate in finals:
        if len(candidate) < len(current):
            current = candidate
    return current


# ---------------------------------------------------------------- arm B ----
COMPILE_BUILD = ROOT / "experiments/v22-roadmap/fromzero/compilebuild"


def _constructor_program(row, tool, seed, params):
    q = unpack(row)
    cmd = [str(COMPILE_BUILD / tool), str(child_seed(row["id"], seed)), str(q[3]),
           *map(str, params)]
    result = subprocess.run(cmd, input=synthesis_data(row, {}), text=True,
                            capture_output=True, timeout=TIMEOUT)
    if result.returncode:
        raise RuntimeError(f"{tool}: {result.stderr[-500:]}")
    proposal = parse_graph(result.stdout)
    if not proposal:
        return None
    program = schedule(q, proposal, {value: index for index, value in enumerate(proposal)})
    if program is None:
        raise ValueError(f"{tool}: unschedulable candidate graph for {row['id']}")
    replay(row, program)
    return program


def v18_base_compilechoice(row):
    cfg = RAW_CONFIG[stratum(row)]
    programs = {"raw": _constructor_program(row, cfg["tool"], cfg["seed"], cfg["params"])}
    usable = propose_hubs(row)
    configs = [("hub1", usable[:1])] if usable else []
    if len(usable) >= 2:
        configs.append(("hub12", usable[:2]))
    for name, hubs in configs:
        context = dict(row)
        context["targets"] = json.dumps(sorted(set(json.loads(row["targets"])) | set(hubs)))
        try:
            prog = _constructor_program(context, cfg["tool"], cfg["seed"], cfg["params"])
        except Exception:
            continue
        if prog is None:
            continue
        replay(row, prog)
        programs[name] = prog
    return min(programs.values(), key=len)


def search_v19_compilechoice(row):
    current = v18_base_compilechoice(row)
    for name, tool, seed, params, domain, reads_input in STAGES:
        if not _matches(domain, row):
            continue
        if reads_input:
            candidate = _invoke_optimizer(row, tool, seed, params, current)
        else:
            candidate = _constructor_program(row, tool, seed, params)
        if candidate is not None and len(candidate) < len(current):
            current = candidate
    finals = []
    for name, tool, seed, params in FINAL_STAGES:
        candidate = _invoke_optimizer(row, tool, seed, params, current)
        if candidate is not None and len(candidate) < len(current):
            finals.append(candidate)
    for candidate in finals:
        if len(candidate) < len(current):
            current = candidate
    return current
