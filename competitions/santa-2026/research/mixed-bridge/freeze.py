"""Freeze by graph class, strata and historical win/no-win; no proposal search."""
from profile import *
def main():
    a=argparse.ArgumentParser();a.add_argument("profile",type=Path);a.add_argument("out",type=Path);z=a.parse_args()
    rs=list(rows(z.profile).values());pool=[r for r in rs if int(r["eligible"])]
    samples={"dev":[],"check":[]}
    for s in ("independent","bands","compact"):
        for past_win in (False,True):
            cand=[r for r in pool if r["stratum"]==s and (int(r["historical_saved"])>0)==past_win]
            chosen=sorted(cand,key=lambda r:hashlib.sha256(("santa-mixed-bridge-v1|"+r["id"]).encode()).hexdigest())[:4]
            for phase,group in (("dev",chosen[:2]),("check",chosen[2:])):
                samples[phase].extend(r["id"] for r in group)
    result=dict(base_commit="534dda7850e255da42880d3a46b3228597c7b294",base_sha256=BASE_SHA,official_sha256=OFFICIAL_SHA,
        old_sha256=OLD_SHA,profile_sha256=sha(z.profile),eligible=len(pool),
        selection="unique output graph, >=8% exits with >=2 individually private non-target ancestors, >=1 pair of distinct target exits with disjoint private branches, neither an ancestor nor sharing a non-seed direct operand; each V18 stratum, historical strict improvement yes/no, hash order first two dev next two check",
        samples=samples,seed=20261225,bridge_cpu_seconds=3.0,arm_search_cpu_seconds=10.0,
        arm_hard_cpu_seconds=12.0,batch_hard_cpu_seconds=144.0,workers=4,
        thresholds=dict(B_saved=12,A_minus_B=6,win_vs_A=3,leave_largest=1,bridge_saved=6,bridge_wins=3,B_A_cpu_ratio=1.10),
        reason="617 related cases need 591 savings, indicative average 0.958; 12-step B floor on 12 dev cases is an efficacy target not a statistical extrapolation; only expand after both phases pass",
        protocol="A existing v21 --cpu --multi-temp, --threads 1, one fixed seed; B deterministic exact two-new-value common bridge on disjoint private branches up to 3 CPU s, then same v21 on legal best with remaining same total 10 CPU s target; both hard 12 CPU s per puzzle; alternate AB/BA; no variants/other input, no extra runs; strict legal improvements only. Retain prepass separate attribution. Both batches same gates. No blind full batch.")
    with z.out.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
if __name__=="__main__":main()
