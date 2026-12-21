"""Strictly merge only the sealed, independently replayed small A/B outputs."""
from profile import *
import subprocess
def main(a):
    q,b,_=load(a.puzzles)
    out=a.output
    if out.exists():raise FileExistsError(out)
    phase=a.phase.resolve()
    summary=json.loads((phase/"summary.json").read_text())
    expected=json.loads((HERE/"freeze.json").read_text())["samples"][a.label]
    receipts=summary["receipts"];chosen={i:dict(r) for i,r in b.items()};ledger=[]
    for arm in ("A","B"):
        p=phase/(arm+".csv");r=receipts[arm]
        if sha(p)!=r["submission_sha256"] or r["validated"]!=len(expected):raise ValueError("unsealed arm")
        # Require both independent verification receipts, not only summary.
        py=json.loads((phase/(arm+".python.json")).read_text());js=json.loads((phase/(arm+".bigint.json")).read_text())
        if any(js[k]!=v for k,v in py.items()) or js!=r:raise ValueError("receipt mismatch")
        cand=rows(p)
        if set(cand)!=set(expected):raise ValueError("cohort mismatch")
        for i,entry in cand.items():
            old=json.loads(chosen[i]["program"]);new=json.loads(entry["program"])
            replay(q[i],new)
            if len(new)<len(old):
                chosen[i]=entry.copy()
                ledger.append(dict(id=i,source=arm,old_steps=len(old),new_steps=len(new),saved=len(old)-len(new),
                                   old_program_sha256=digest(old),new_program_sha256=digest(new),source_csv_sha256=sha(p)))
    for i,entry in chosen.items():
        prev=json.loads(b[i]["program"]);now=json.loads(entry["program"])
        if len(now)>len(prev) or (len(now)==len(prev) and now!=prev):raise ValueError("non-strict replacement")
    write(out,list(chosen.values()))
    py_path=Path(str(out)+".python.json");js_path=Path(str(out)+".bigint.json")
    subprocess.run([sys.executable,str(ROOT/"src/verify.py"),str(a.puzzles),str(out),"--report",str(py_path)],check=True,stdout=subprocess.DEVNULL)
    with js_path.open("w") as fp:subprocess.run(["node",str(ROOT/"research/joint-search/replay.cjs"),str(a.puzzles),str(out)],check=True,stdout=fp)
    py,js=json.loads(py_path.read_text()),json.loads(js_path.read_text())
    if py["score"]!=131590-sum(x["saved"] for x in ledger) or py["validated"]!=1000 or any(js[k]!=v for k,v in py.items()):raise ValueError("full replay mismatch")
    report=dict(base_sha256=BASE_SHA,base_score=131590,score=py["score"],saved=131590-py["score"],
                replaced=len({x["id"] for x in ledger}),replacements=ledger,python=py,bigint=js,
                phase_passed=summary["passed"],note="A/B result fusion for mixed candidate; not an efficacy measurement or a new official archive")
    Path(str(out)+".merge.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--puzzles",type=Path,required=True);p.add_argument("--phase",type=Path,required=True)
    p.add_argument("--label",choices=("dev","check"),required=True);p.add_argument("--output",type=Path,required=True)
    main(p.parse_args())
