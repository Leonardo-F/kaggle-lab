"""Forensic replay only after an aborted Sol holdout. Never runs or scores a search."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import probe as p
from sol_check import check_frozen, digest
from sol_replay import row_dual


def audit(qs, source, out):
    rows, base, m = check_frozen(qs, source, out)
    p.require((out / "failure.json").is_file() and not (out / "summary.json").exists(),
              "requires an aborted run, not a complete experiment")
    failure = json.loads((out / "failure.json").read_text())
    dest = out / "partial"
    dest.mkdir()
    status = []
    tasks = []
    by_label = {k: {} for k in p.LABELS}
    arm_ledgers = []
    for entry in m["entries"]:
        i, order = entry["id"], entry["order"]
        folder = out / "cases" / i
        old = base[i]
        row = rows[i]
        x = {"input": old}
        arms = {}
        for arm in order:
            path = folder / f"{i}-{arm}.json"
            if not path.exists():
                break
            rec = json.loads(path.read_text())
            detail = rec["log"]
            p.require(math.isfinite(detail["cpu"]) and 0 < detail["cpu"] <= 64, "completed arm CPU")
            new, pure = rec["program"], rec["pure"]
            p.require(len(new) <= len(pure) <= len(old), "nonmonotone program")
            if arm == "A":
                p.require(pure == old and detail["join"] is None, "A input")
            else:
                d = detail["join"]
                t, cut = p.select(row, old)
                q = p.unpack(row)
                g, _ = p.graph(q, old)
                p.require(t == d["target"] and len(cut) == entry["cost"] and
                          d["old"] == [[op, a, b, z] for z, (op, a, b) in g.items() if z in cut],
                          "cut/old recipes")
                p.require(len(d["candidates"]) == d["hits"] and d["paid"] == entry["paid_count"], "witness count")
                for w in d["candidates"]:
                    p.apply_steps(q, old, t, cut, w)
                if "chosen" in d:
                    h, _ = p.apply_steps(q, old, t, cut, d["candidates"][d["chosen"]])
                    p.require(p.graph(q, pure)[0] == h and len(pure) < len(old), "pure graph")
                else:
                    p.require(pure == old, "unattributed pure changes")
                x["pure"] = pure
            x[arm] = new
            arms[arm] = detail
        err = folder / "failure.json"
        pair = folder / "pair.json"
        if pair.exists():
            pair_record = json.loads(pair.read_text())
            ledger = pair_record["ledger"]
            p.require(set(arms) == {"A", "B"} and pair_record["programs"] == x and
                      ledger["id"] == i and ledger["order"] == order and
                      ledger["stratum"] == entry["stratum"] and
                      all(ledger[a] == v for a, v in arms.items()) and
                      ledger["hashes"] == {k: digest(v) for k, v in x.items()}, "pair record")
            state = "complete"
        elif err.exists():
            state = "failed"
        elif folder.exists():
            state = "interrupted"
        else:
            state = "not_started"
        record = dict(id=i, stratum=entry["stratum"], cost=entry["cost"], order=order,
                      status=state, H=len(old), completed_arms=list(arms))
        if err.exists():
            record["error"] = json.loads(err.read_text())
        for a, detail in arms.items():
            record[a] = len(x[a])
            record["cpu_"+a] = detail["cpu"]
        if "pure" in x:
            record["pure"] = len(x["pure"])
        if state == "complete":
            record["A_minus_B"] = len(x["A"]) - len(x["B"])
            record["A_minus_pure"] = len(x["A"]) - len(x["pure"])
        if arms:
            record["hashes"] = {k: digest(v) for k, v in x.items()}
            tasks.append((row, x))
            for k, program in x.items():
                by_label[k][i] = program
            arm_ledgers.append(dict(id=i, arms=arms))
        status.append(record)
    counts = Counter(r["status"] for r in status)
    p.require(counts["complete"] == failure["completed"] and counts["failed"] >= 1, "coordinator receipt mismatch")
    with ProcessPoolExecutor(8) as pool:
        single = dict(pool.map(row_dual, tasks))
    batch = {}
    for k, data in by_label.items():
        sub = dest / f"{k}.csv"
        p.write(sub, [p.answer(i, program) for i, program in data.items()])
        with TemporaryDirectory() as tmp:
            q = Path(tmp) / "puzzles.csv"
            p.write(q, [rows[i] for i in data])
            result = p.dual(q, sub)
        p.require(result["python"]["validated"] == len(data) and
                  result["python"]["score"] == sum(map(len, data.values())) and
                  result["python"]["submission_sha256"] == p.sha(sub), "partial batch replay")
        batch[k] = result
    summary = dict(status="aborted_cpu_violation", counts=dict(counts),
                   completed_arms=sum(len(r["completed_arms"]) for r in status),
                   dual_replayed_programs=sum(map(len, by_label.values())),
                   dual_replay_counts={k: len(v) for k, v in by_label.items()},
                   failed=failure, formal_gate="not_evaluated", passed=False,
                   note="Partial forensic replay only. No aggregate efficacy assessment, retries, or completion of the cohort.")
    p.save(dest / "status.json", status)
    p.save(dest / "arm_ledgers.json", arm_ledgers)
    p.save(dest / "replay.json", dict(batch=batch, single=single))
    p.save(dest / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for k in ("puzzles", "source", "out"):
        a.add_argument(k, type=Path)
    z = a.parse_args()
    audit(z.puzzles, z.source, z.out)
