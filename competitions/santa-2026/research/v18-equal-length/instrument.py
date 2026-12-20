"""Build a shadow of exactly the V18 sources; production files are never edited."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = ROOT / "src/algorithms/native"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def edit(path, replacements):
    s = path.read_text()
    for old, new in replacements:
        assert s.count(old) == 1, (path, old, s.count(old))
        s = s.replace(old, new)
    path.write_text(s)

# Include all legal scored options, not the ones that were pruned before scoring.
# No changes to best, noise draw sequence, or refine pruning.
CACHE = r'''
    map<size_t,vector<Graph>> candidates;
    bool direct_hit=false;

    bool valid_plan(const Graph& g) const {
        vector<I> made;
        auto known=[&](I v) {
            int i=a.find(v);
            return (i>=0 && i<a.n) || find(made.begin(),made.end(),v)!=made.end();
        };
        for (auto e:g) {
            if (known(e.v) || !known(e.a) || !known(e.b) ||
                min({e.v,e.a,e.b})<1 || max({e.v,e.a,e.b})>a.limit) return false;
            bool valid=false;
            switch(e.op) {
                case '+': valid=Wide(e.a)+e.b==e.v; break;
                case '-': valid=Wide(e.a)-e.b==e.v; break;
                case '*': valid=Wide(e.a)*e.b==e.v; break;
                case '/': valid=Wide(e.v)*e.b==e.a; break;
            }
            if (!valid) return false;
            made.push_back(e.v);
        }
        return true;
    }
    void remember(const Graph& g) {
        auto& group=candidates[g.size()];
        if (group.size()==4 || !valid_plan(g)) return;
        if (none_of(group.begin(),group.end(),[&](const Graph& h){return equal_length::same(g,h);}))
            group.push_back(g);
    }
'''
SELECT = r'''
    // Called only after the unchanged local solve/refine chose its winner.
    // At frozen shortlist=1 the selected original is the only scored target.
    Graph equal_choice(const Graph& old,const Graph& prefix,bool hint) {
        if (direct_hit || hint || !equal_length::originals().count(target) || old.empty()) {
            equal_length::choice(target,prefix.size(),old.size(),0,-1,-1,false);
            return old;
        }
        if (!equal_length::same(old,winner)) throw logic_error("winner mismatch");
        const auto& group=candidates[old.size()];
        if (group.empty()) {
            equal_length::choice(target,prefix.size(),old.size(),0,-1,-1,false);
            return old;
        }
        vector<I> covered;
        for (auto e:old) if (equal_length::originals().count(e.v)) covered.push_back(e.v);
        double cost=price(old);
        int before=equal_length::depth_count(prefix,old), best_d=before, offered=0;
        const Graph* best_plan=&old;
        for (const auto& g:group) {
            if (equal_length::same(g,old) || price(g)>cost) continue;
            if (any_of(covered.begin(),covered.end(),[&](I t){
                return none_of(g.begin(),g.end(),[&](Step e){return e.v==t;});
            })) continue;
            ++offered;
            int d=equal_length::depth_count(prefix,g);
            if (d<best_d) {best_d=d; best_plan=&g;}
        }
        bool switched=equal_length::active() && best_plan!=&old;
        equal_length::choice(target,prefix.size(),old.size(),offered,before,best_d,switched);
        return switched ? *best_plan : old;
    }
'''

def build(out):
    out.mkdir(parents=True, exist_ok=False)
    shadow=out/"native"
    shutil.copytree(NATIVE,shadow,ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HERE/"trace.hpp",shadow/"trace.hpp")
    # arrange is included explicitly before trace; include guards preserve order.
    edit(shadow/"beam.hpp",[
        ('#include "shelf.hpp"', '#include "shelf.hpp"\n#include "arrange.hpp"\n#include "trace.hpp"\n#include <map>'),
        ('    double price(const Graph& g) const {',CACHE+'\n    double price(const Graph& g) const {'),
        ('        double score = price(g) + rng.unit() * noise;',
         '        double score = price(g) + rng.unit() * noise;\n        remember(g);'),
        ('    Graph solve(I x) {', SELECT+'\n    Graph solve(I x) {\n        candidates.clear();\n        direct_hit=false;'),
        ('        if (hit >= 0) {','        if (hit >= 0) {\n            direct_hit=true;'),
        ('            if (todo.empty()) for (I t : p.targets)', 
         '            bool hint_phase=!todo.empty();\n            if (todo.empty()) for (I t : p.targets)'),
        ('            if (chosen.empty()) binary(selected);',
         '            if (shortlist!=1) throw logic_error("research shortlist must be 1");\n'
         '            if (!chosen.empty()) chosen=engine.equal_choice(chosen,g,hint_phase);\n'
         '            if (chosen.empty()) binary(selected);'),
    ])
    edit(shadow/"refine.hpp",[
        ('            if (todo.empty()) for (I t:ahead)', 
         '            bool hint_phase=!todo.empty();\n            if (todo.empty()) for (I t:ahead)'),
        ('            if (chosen.empty()) b.binary(selected);',
         '            if (b.shortlist!=1) throw logic_error("research shortlist must be 1");\n'
         '            if (!chosen.empty()) chosen=engine.equal_choice(chosen,b.g,hint_phase);\n'
         '            if (chosen.empty()) b.binary(selected);'),
    ])
    for tool,loop,call,fallback in [
        ("refine","for (int j=0;j<attempts && lower;++j) {","rescue(p,g,rng,16500)","rescue(p,best,rng,50000)"),
        ("bands","for (int j=0;j<tries && lower;++j) {","rescue(p,g,rng,13000)","rescue(p,best,rng,50000)"),
        ("ladder","if (j==attempts && !best.empty()) break;","rescue(p,g,rng,18500)",None),
    ]:
        rep=[(loop,loop+"\n        equal_length::begin(j);"),
             (call,"equal_length::traced_"+call[:-1]+(",j==attempts)" if tool=="ladder" else ")"))]
        if fallback:
            rep += [( "best=Builder(p,rng,6,width,0,1,0,0).run(true);",
                      "equal_length::begin("+("attempts" if tool=="refine" else "tries")+");\n        best=Builder(p,rng,6,width,0,1,0,0).run(true);"),
                    (fallback,"equal_length::traced_"+fallback[:-1]+",true)")]
        edit(shadow/(tool+".cpp"),rep)
    # Toolchain frozen once for both arms. Build only needed binaries.
    compiler=shutil.which(os.environ.get("SANTA_CXX","g++"))
    if not compiler: raise RuntimeError("missing compiler")
    compiler=str(Path(compiler).resolve())
    meta={"compiler":subprocess.check_output([compiler,"--version"],text=True),
          "flags":["-O3","-std=c++17"], "commands":[], "binaries":{},
          "source_hashes":{str(p.relative_to(NATIVE)):sha(p) for p in NATIVE.rglob("*") if p.is_file() and "__pycache__" not in p.parts},
          "shadow_hashes":{str(p.relative_to(shadow)):sha(p) for p in shadow.rglob("*") if p.is_file()}}
    for tool,stem,flags in [("refine","refine",[]),("bands","bands",[]),("ladder","ladder",[]),
                           ("bloom","fractional_graph",["-DINDEX_MODE=2","-DFRACTION_MODE=0"])]:
        cmd=[compiler,*meta["flags"],*flags,"-o",str(out/tool),str(shadow/(stem+".cpp"))]
        subprocess.run(cmd,check=True,timeout=180)
        meta["commands"].append(cmd)
        meta["binaries"][tool]=sha(out/tool)
    (out/"build.json").write_text(json.dumps(meta,indent=2)+"\n")

if __name__=="__main__":
    build(Path(sys.argv[1]).resolve())
