"""One deterministic official-input-only dev/check freeze; never reads answers."""
from pathlib import Path
import sys,json,hashlib,argparse,tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"v18-cone-count"))
from runner import load_rows,v18,DIAG_IDS,dump,write_csv,sha,OFFICIAL_SHA
def freeze(source,out):
    rows,fields=load_rows(source)
    old=json.loads((HERE.parent/"v18-p1/frozen.json").read_text())
    prior=json.loads((HERE.parent/"v18-cone-count/freeze.json").read_text())
    excluded=set(DIAG_IDS)|set(prior["ids"])|{i for v in old["cohorts"].values() if isinstance(v,dict) for i in v.get("ids",[])}
    samples={"dev":[],"check":[]}
    for s,minimum in (("independent",1400),("bands",1400),("compact",800)):
        candidates=[(hashlib.sha256(("santa-joint-pair-v1|"+i).encode()).hexdigest(),i,n)
                    for i,r in rows.items() if i not in excluded and v18.stratum(r)==s
                    and (n:=sum(x.bit_length() for x in json.loads(r["targets"])))>=minimum]
        choices=sorted(candidates)[:4]
        for phase,group in (("dev",choices[:2]),("check",choices[2:])):
            samples[phase].extend(dict(id=i,stratum=s,bit_sum=n) for _,i,n in group)
    with tempfile.TemporaryDirectory() as tmp:
        for label,group in list(samples.items()):
            p=Path(tmp)/"subset.csv";write_csv(p,[rows[g["id"]] for g in group],fields)
            samples[label]=dict(rows=group,subset_sha256=sha(p))
    result=dict(base="cef35dd2d8768b3bb8cf4933d5ec591423ba3e68",official_sha256=OFFICIAL_SHA,
                selection="exclude V18 P1 dev/check, previous cone dev and diagnostics; stratum minimum bit sums 1400/1400/800; SHA256(santa-joint-pair-v1|id) first 2 dev, next 2 check per stratum",
                samples=samples, arm_cpu_seconds=150,puzzle_arm_cpu_seconds=40,
                thresholds=dict(net_steps=6,wins=3,excluding_best=1,main_net=1,compact_min=-2,
                                max_B_A_cpu_ratio=1.10,winning_puzzles_with_retained_pair_share=2),
                protocol="fixed right-first V18 raw+hub1+hub12 8 attempts polish 0 same Bloom and scheduler; pair first two ranked missing original targets in one active todo stage; one beam/refine per goal against same prefix; 4 shortest distinct already-scored value sets + original winner, strict minimum union with newly shared nonoriginal value, stable ties, otherwise original winner union; no parameter sweep; stop on any dev gate failure; identical gate for untouched check; alternate AB/BA",
                note="Both arms use identical limits, not equalized elapsed work. No wasted delay or extra attempts to spend slack. All output CSVs must pass both independent replays. Pair retention is measured from final selected graph, not merely proposed.")
    if out.exists():raise FileExistsError(out)
    dump(out,result)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("out",type=Path);a=p.parse_args();freeze(a.source,a.out)
