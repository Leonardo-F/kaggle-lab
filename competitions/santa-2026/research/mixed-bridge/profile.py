"""Linear graph-structure audit of frozen H, no candidate generation."""
import argparse,csv,json,hashlib,sys,collections
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"src"))
from algorithms.common import unpack,replay
from algorithms.raw_v18 import stratum
BASE=ROOT/"submissions/joint-best-per-puzzle-score-131590.csv"
OLD=ROOT/"submissions/joint-best-per-puzzle-score-132487.csv"
BASE_SHA="1c1a7f3b0670e26ebb062f2a664d2a9ee6a56ea6d75d944d4d8b82ff5afad4c5"
OLD_SHA="2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9"
OFFICIAL_SHA="b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rows(p):
    with open(p,newline="") as f:return {r["id"]:r for r in csv.DictReader(f)}
def load(p):
    for f,h in ((p,OFFICIAL_SHA),(BASE,BASE_SHA),(OLD,OLD_SHA)):
        if sha(f)!=h:raise ValueError(f"wrong input {f}")
    q,b,o=map(rows,(p,BASE,OLD))
    if len(q)!=1000 or q.keys()!=b.keys() or q.keys()!=o.keys():raise ValueError("IDs")
    if sum(len(json.loads(r["program"])) for r in b.values())!=131590:raise ValueError("score")
    return q,b,o
def digest(obj):return hashlib.sha256(json.dumps(obj,separators=(",",":"),sort_keys=True).encode()).hexdigest()
def write(p,rs):
    with open(p,"x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rs[0]),lineterminator="\n");w.writeheader();w.writerows(rs)
def audit(q,b,o):
    data=[]
    for pid,r in q.items():
        prog=json.loads(b[pid]["program"]);s,t,_,_=unpack(r);ss,ts=set(s),set(t)
        trace=replay(r,prog,trace=True);g={z:(x,y) for op,x,y,z in trace}
        unique=len(set(g)-ss);duplicate=len(prog)-unique
        need=collections.Counter(v for a in g.values() for v in set(a))
        def ancestors(v):
            seen=set();todo=[v]
            while todo:
                x=todo.pop()
                if x not in seen and x in g:
                    seen.add(x);todo.extend(g[x])
            return seen
        def private(v):
            ns=need.copy();todo=list(set(g[v]));rr=set()
            while todo:
                x=todo.pop();ns[x]-=1
                if ns[x]==0 and x in g and x not in ts|ss and x not in rr:
                    rr.add(x);todo.extend(set(g[x]))
            return rr
        old=len(json.loads(o[pid]["program"]))
        pv={v:private(v) for v in g if v not in ss}
        eligible={v:a for v,a in pv.items() if v in ts and len(a)>=2}
        anc={v:ancestors(v) for v in eligible}
        pairs=0;max_release=0
        vals=sorted(eligible)
        for ix,x in enumerate(vals):
            for y in vals[ix+1:]:
                if x in anc[y] or y in anc[x] or eligible[x]&eligible[y] or (set(g[x])&set(g[y]))-ss:continue
                pairs+=1;max_release=max(max_release,len(eligible[x])+len(eligible[y]))
        exits=sum(len(v)>=2 for v in pv.values())
        data.append(dict(id=pid,stratum=stratum(r),steps=len(prog),old_steps=old,historical_saved=old-len(prog),
                         duplicates=duplicate,private_roots=exits,target_private_roots=len(eligible),disjoint_target_pairs=pairs,
                         max_pair_private_release=max_release,eligible=int(duplicate==0 and 100*exits>=8*len(prog) and pairs>0),
                         input_program_sha256=digest(prog)))
    return data
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("puzzles",type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    data=audit(*load(a.puzzles));write(a.out,data)
    for name,rs in (("eligible",[x for x in data if x["eligible"]]),("other",[x for x in data if not x["eligible"]])):
        print(name,len(rs),collections.Counter(x["stratum"] for x in rs),"prior_actual_saving",sum(x["historical_saved"] for x in rs),
              "prior_wins",sum(x["historical_saved"]>0 for x in rs),"mean_length",sum(x["steps"] for x in rs)/len(rs),
              "total_pairs",sum(x["disjoint_target_pairs"] for x in rs))
