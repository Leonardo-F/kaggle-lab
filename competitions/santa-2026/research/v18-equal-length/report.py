"""Extract non-input audit tables; never rerun a constructor or read a seed solution."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from run import csv_write,dump,pair,sha,ROOT

def main(out,dest):
    dest.mkdir(parents=True,exist_ok=False)
    records=[json.loads(l) for l in (out/"records.jsonl").read_text().splitlines()] if (out/"records.jsonl").exists() else []
    # Full record snapshots contain raw programs, graphs and values; Git tables
    # retain only metrics/hashes. The raw local files are not redistributed.
    attempts=[];candidates=[];ledger=[];arms=[]
    fields=next(csv.reader((ROOT/"docs/roadmap/rows.template.csv").open()))
    for r in records:
        arms.append(dict(id=r["id"],stratum=r["stratum"],arm=r["arm"],a=r["a"],R=r["R"],g=r["g"],
            selected=r["selected"],selected_switches=r["selected_switches"],G=r["G"],
            cpu_seconds=r["cpu_seconds"],wall_seconds=r["wall_seconds"],bloom_cpu_seconds=r["bloom"]["cpu_seconds"],
            bloom_wall_seconds=r["bloom"]["wall_seconds"],hub_count=len(r["bloom"]["usable"]),
            D=r["metrics"]["D"],N=r["metrics"]["N"],peak=r["metrics"]["peak"],
            duplicate=r["metrics"]["duplicate"],recompute=r["metrics"]["recompute"],
            irrelevant=r["metrics"]["irrelevant"],program_sha256=r["metrics"]["program_sha256"]))
        best=None;best_hash=None;last="";lineage=[];root=r["config"]["label"]
        for index,c in enumerate(r["candidates"],1):
            m=c.get("program_metric",{}); g=c["graph_metric"]
            candidate_steps=m.get("steps"); candidate_hash=m.get("program_sha256")
            old=best;old_hash=best_hash
            chosen=candidate_steps is not None and (best is None or candidate_steps<best)
            if chosen:
                best=candidate_steps;best_hash=candidate_hash;last=c["name"]
            lineage.append(f'{c["name"]}={candidate_steps if candidate_steps is not None else "reject"}')
            info=dict(id=r["id"],stratum=r["stratum"],arm=r["arm"],candidate=c["name"],seed=c["seed"],
                      status=c["status"],selected=c["name"]==r["selected"],selected_attempt=c["selected_attempt"],
                      hub_count=len(c["hubs"]),fallback=c["fallback"],attempts=len(c["attempts"]),
                      cpu_seconds=c["cpu_seconds"],wall_seconds=c["wall_seconds"],
                      steps=m.get("steps"),program_sha256=m.get("program_sha256"),
                      graph_sha256=g["graph_sha256"],N=g["N"],D=g["D"],peak=g["peak"],
                      duplicate=g["duplicate"],recompute=g["recompute"],irrelevant=g["irrelevant"],
                      rejected_native=sum(not a["native_ok"] for a in c["attempts"]),
                      rejected_python_audit=sum(a["python_ok"] is False for a in c["attempts"]),
                      opportunities=sum(a["opportunities"] for a in c["attempts"]),
                      would_switch=sum(a["would_switch"] for a in c["attempts"]),
                      switches=sum(a["switches"] for a in c["attempts"]))
            candidates.append(info)
            values=dict(run_id="v18-equal-length",split=out.name,route="R",arm=r["arm"],id=r["id"],
                        stratum=r["stratum"],stage_order=index,stage_id=c["name"],kind="solver",input_refs="puzzle",
                        seed=c["seed"],before_steps=old,before_program_sha256=old_hash,candidate_steps=candidate_steps,
                        candidate_program_sha256=candidate_hash,after_steps=best,program_sha256=best_hash,
                        net_saved=old-best if old is not None and best is not None else 0,selected=int(chosen),
                        root=root,source=root+"/"+c["name"],last=last,lineage=">".join(lineage),cpu_seconds=c["cpu_seconds"],
                        status=c["status"],reason="strict shorter; equal retains earlier" if chosen else "rejected or not shorter")
            ledger.append({f:values.get(f) for f in fields})
            for a in c["attempts"]:
                be=a["before_metric"];af=a.get("after_metric",{});pm=a.get("program_metric",{})
                attempts.append(dict(id=r["id"],stratum=r["stratum"],arm=r["arm"],candidate=c["name"],
                    attempt=a["attempt"],fallback=a["fallback"],native_ok=a["native_ok"],python_audit_ok=a["python_ok"],
                    native_selected=a["attempt"]==c["selected_attempt"],cpu_seconds=a["cpu_seconds"],wall_seconds=a["wall_seconds"],
                    before_sha=be["graph_sha256"],after_sha=af.get("graph_sha256"),N=be["N"],D=be["D"],peak=be["peak"],
                    duplicate=be["duplicate"],recompute=be["recompute"],irrelevant=be["irrelevant"],
                    legal_steps=pm.get("steps"),program_sha256=pm.get("program_sha256"),
                    choice_count=a["choices"],opportunities=a["opportunities"],would_switch=a["would_switch"],
                    switches=a["switches"],total_added=a["total_added"],failure=a.get("failure")))
    for name,rows in [("attempts.csv",attempts),("candidates.csv",candidates),("rows.csv",ledger),("arms.csv",arms)]:
        if rows:csv_write(dest/name,rows)
    complete_ids={r["id"] for r in records if sum(x["id"]==r["id"] for x in records)==2}
    paired=[r for r in records if r["id"] in complete_ids]
    if paired:
        if (out/"pairs.csv").exists():
            (dest/"pairs.csv").write_bytes((out/"pairs.csv").read_bytes())
        else:csv_write(dest/"pairs.partial.csv",pair(paired))
    for p in out.glob("*.json"):
        (dest/p.name).write_bytes(p.read_bytes())
    # If early stop: run the independent verification on only already-produced
    # arms, explicitly label partial. No partial score is a 24-puzzle result.
    if not (out/"sealed.json").exists() and records:
        with (out/"puzzles.csv").open(newline="") as f:
            rd=csv.DictReader(f);data={r["id"]:r for r in rd};fields=rd.fieldnames
        partial=out/"partial-replay";partial.mkdir(exist_ok=False)
        for arm in "AB":
            rr=[r for r in records if r["arm"]==arm]
            if not rr:continue
            subset=partial/f"{arm}-puzzles.csv"
            csv_write(subset,[data[r["id"]] for r in rr],fields)
            for kind in ["raw","R"]:
                output=partial/f"{arm}-{kind}.csv"
                csv_write(output,[dict(id=r["id"],program=json.dumps(r["programs"][kind],separators=(",",":"))) for r in rr])
                py=Path(str(output)+".python.json");js=Path(str(output)+".bigint.json")
                subprocess.run([sys.executable,str(ROOT/"src/verify.py"),str(subset),str(output),"--report",str(py)],check=True)
                with js.open("w") as f:subprocess.run(["node",str(ROOT/"research/joint-search/replay.cjs"),str(subset),str(output)],check=True,stdout=f)
                a,b=json.loads(py.read_text()),json.loads(js.read_text())
                assert a["puzzles"]==a["validated"]==len(rr) and all(b[k]==v for k,v in a.items())
                for p in (py,js):(dest/("partial-"+p.name)).write_bytes(p.read_bytes())
    manifest=dict(completed_arms=len(records),paired_ids=len(complete_ids),
        completed_arm_counts={a:sum(r["arm"]==a for r in records) for a in "AB"},
        local_evidence={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob("*")) if p.is_file() and "puzzles.csv" not in p.name},
        status="complete" if (out/"sealed.json").exists() else "partial")
    dump(dest/"evidence.json",manifest)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    a=p.parse_args();main(a.run,a.report)
