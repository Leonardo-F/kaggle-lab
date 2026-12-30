"""Export audit metrics and hashes from sealed local evidence, not puzzle/program CSV."""
from pathlib import Path
import argparse,csv,json,shutil
from runner import *

def evidence_manifest(source,dest):
    dump(dest/"evidence.json",{str(p.relative_to(source)):sha(p) for p in sorted(source.rglob("*")) if p.is_file() and p.name!="puzzles.csv"})

def diagnosis(source,dest):
    if not (source/"sealed.json").exists():raise ValueError("diagnosis not sealed")
    dest.mkdir(parents=True,exist_ok=False)
    for name in ("metadata","raw","first-divergence","fingerprints","comparison","summary","sealed"):
        shutil.copyfile(source/(name+".json"),dest/(name+".json"))
    for path in source.glob("*-receipts.json"):shutil.copyfile(path,dest/path.name)
    fp=json.loads((source/"fingerprints.json").read_text())
    with (ROOT/"docs/reports/v18-p1/full-rows.csv").open(newline="") as f:
        old={(x["id"],"raw" if x["arm"]=="A" else ("hub12" if x["stage_id"].endswith("hub1+hub2") else "hub1")):x
             for x in csv.DictReader(f) if x["id"] in fp["left_counterfactual"]}
    table=[]
    for i,one in fp["left_counterfactual"].items():
        for name,v in one["candidates"].items():
            h=old[i,name];p=v["metric"]["program_sha256"]
            table.append(dict(id=i,candidate=name,seed=v["seed"],old_seed=int(h["seed"]),old_steps=int(h["candidate_steps"]),
                   left_steps=v["metric"]["steps"],right_steps=fp["right_1"][i]["candidates"][name]["metric"]["steps"],
                   historical_hash=h["candidate_program_sha256"],left_hash=p,right_hash=fp["right_1"][i]["candidates"][name]["metric"]["program_sha256"],
                   match=(p==h["candidate_program_sha256"] and v["seed"]==int(h["seed"]))))
    write_csv(dest/"historical-candidate-match.csv",table)
    oldf=json.loads((ROOT/"research/v18-p1/frozen.json").read_text())
    checks={t:{p:sha(ROOT/"src/algorithms/native"/p)==h for p,h in rec["manifest"]["sources"].items()} for t,rec in oldf["tools"].items()}
    dump(dest/"frozen-source-match.json",checks)
    evidence_manifest(source,dest)

def experiment(source,dest):
    if not (source/"summary.json").exists():raise ValueError("A/B not complete; preserve failure logs separately")
    dest.mkdir(parents=True,exist_ok=False)
    for filename in ("metadata.json","summary.json","pairs.csv"):
        shutil.copyfile(source/filename,dest/filename)
    shutil.copyfile(source/"identity/identity.json",dest/"identity.json")
    for path in source.glob("*.csv.*.json"):shutil.copyfile(path,dest/path.name)
    records=[json.loads(x) for x in (source/"records.jsonl").read_text().splitlines()]
    candidate=[];aggregate={}
    for arm in "AB":
        chosen=[r for r in records if r["arm"]==arm];events=[]
        for r in chosen:
            for key,v in r["candidates"].items():
                e=v.get("cone_trace",[]);events.extend(e)
                m=v.get("metric",{});n=v.get("native_summary",{});win=n.get("try")
                candidate.append(dict(id=r["id"],stratum=r["stratum"],arm=arm,candidate=key,
                    chosen=key==r["winner"],seed=v.get("seed"),input_sha256=v.get("input_sha256"),
                    native_sha256=v.get("native_sha256"),program_sha256=m.get("program_sha256"),
                    score=m.get("steps"),N=m.get("N"),intermediates=m.get("intermediates"),excess=m.get("excess"),
                    cone_values_sha256=m.get("cone_values_sha256"),native_winner_attempt=win,
                    cpu_seconds=v.get("cpu_seconds"),wall_seconds=v.get("wall_seconds"),native_summary=json.dumps(n,separators=(",",":")),
                    evaluated=sum(x["evaluated"] for x in e),decisions=len(e),
                    strict_opportunities=sum(x["best_cost"]<x["old_cost"] for x in e),
                    switches=sum(x["switch"] for x in e),
                    length_changed_switches=sum(x["switch"] and x["old_added"]!=x["best_added"] for x in e),
                    longer_switches=sum(x["switch"] and x["old_added"]<x["best_added"] for x in e),
                    local_savings=sum(x["old_cost"]-x["best_cost"] for x in e if x["switch"]),
                    winning_switches=sum(x["switch"] for x in e if x["attempt"]==win),
                    status=v.get("error","legal")))
        aggregate[arm]=dict(decisions=len(events),evaluated=sum(e["evaluated"] for e in events),
            strict_opportunities=sum(e["best_cost"]<e["old_cost"] for e in events),
            switches=sum(e["switch"] for e in events),length_changed_switches=sum(e["switch"] and e["old_added"]!=e["best_added"] for e in events),
            longer_switches=sum(e["switch"] and e["old_added"]<e["best_added"] for e in events),
            local_savings=sum(e["old_cost"]-e["best_cost"] for e in events if e["switch"]))
    write_csv(dest/"candidates.csv",candidate)
    dump(dest/"decision-aggregate.json",aggregate);evidence_manifest(source,dest)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("kind",choices=("diagnosis","experiment"));p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    (diagnosis if a.kind=="diagnosis" else experiment)(a.run,a.out)
