"""Build the explicit-right cloud baseline + optional prospective pair blocks."""
from pathlib import Path
import argparse,sys,shutil,json,os,subprocess
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"v18-cone-count"))
from build import order_sources,edit,sha,NATIVE,FLAGS,TOOLS,CONSTRUCTORS

def patch(s):
    shutil.copy(HERE/"pair.hpp",s/"pair.hpp")
    b=s/"beam.hpp"
    edit(b,'#include "shelf.hpp"','#include "shelf.hpp"\n#include "pair.hpp"')
    edit(b,'    Graph winner;','    Graph winner;\n    bool collect_pair=false;\n    vector<Graph> pair_plans;')
    edit(b,'        double score = price(g) + rng.unit() * noise;',
         '        double score = price(g) + rng.unit() * noise;\n        if(collect_pair) paired::observe(pair_plans,g);')
    edit(b,'    Graph solve(I x) {','    void collect(bool yes) {collect_pair=yes;pair_plans.clear();}\n'
         '    const vector<Graph>& alternatives() const {return pair_plans;}\n    Graph solve(I x) {')
    edit(b,'                Graph plan = engine.solve(t);',
         '                engine.collect(paired::enabled() && paired::originals().count(t));\n                Graph plan = engine.solve(t);')
    edit(b,'            if (chosen.empty()) binary(selected);',
         '''            if(paired::enabled() && shortlist!=1)throw logic_error("pair expects shortlist=1");
            if(I partner=paired::partner(options,selected,chosen)) {
                auto first=engine.alternatives();
                engine.collect(true);
                Graph other=engine.solve(partner);
                if(!other.empty())chosen=paired::choose(p,pool,selected,partner,chosen,other,first,engine.alternatives());
            }
            if (chosen.empty()) binary(selected);''')
    r=s/"refine.hpp"
    edit(r,'                Graph g=engine.solve(t);',
         '                engine.collect(paired::enabled() && paired::originals().count(t));\n                Graph g=engine.solve(t);')
    edit(r,'            if (chosen.empty()) b.binary(selected);',
         '''            if(paired::enabled() && b.shortlist!=1)throw logic_error("pair expects shortlist=1");
            if(I partner=paired::partner(options,selected,chosen)) {
                auto first=engine.alternatives();
                engine.collect(true);
                Graph other=engine.solve(partner);
                if(other.size()>=4 && span)other=Refine(engine,span).improve(mode);
                if(!other.empty())chosen=paired::choose(p,b.pool,selected,partner,chosen,other,first,engine.alternatives());
            }
            if (chosen.empty()) b.binary(selected);''')
    # Report every native rescue result, including cases not in legacy summary.
    for tool,(_,_,_,_,loop,_) in CONSTRUCTORS.items():
        edit(s/(tool+".cpp"),loop,loop+'\n        paired::begin(j);')
    edit(s/"refine.cpp",'        bool legal=rescue(p,g,rng,16500);',
         '        bool legal=rescue(p,g,rng,16500);\n        paired::scheduled(legal,raw);')
    edit(s/"bands.cpp",'        bool ok=rescue(p,g,rng,13000);',
         '        bool ok=rescue(p,g,rng,13000);\n        paired::scheduled(ok,n);')
    edit(s/"ladder.cpp",'        } else if (!rescue(p,g,rng,18500)) continue;',
         '        } else { bool legal=rescue(p,g,rng,18500); paired::scheduled(legal,before); if(!legal)continue; }')
    edit(s/"refine.cpp",'        if (!rescue(p,best,rng,50000)) throw runtime_error("fallback");',
         '        paired::begin(-1); int raw=best.size(); bool legal=rescue(p,best,rng,50000); paired::scheduled(legal,raw); if(!legal)throw runtime_error("fallback");')
    edit(s/"bands.cpp",'        if (!rescue(p,best,rng,50000)) throw runtime_error("fallback");',
         '        paired::begin(-1); int raw=best.size(); bool legal=rescue(p,best,rng,50000); paired::scheduled(legal,raw); if(!legal)throw runtime_error("fallback");')

def build(out):
    out=out.resolve();out.mkdir(parents=True,exist_ok=False);s=out/"native"
    shutil.copytree(NATIVE,s,ignore=shutil.ignore_patterns("__pycache__"))
    order_sources(s,False);patch(s)
    compiler=str(Path(shutil.which(os.environ.get("SANTA_CXX","g++"))).resolve())
    meta=dict(variant="joint-pair",compiler=compiler,version=subprocess.check_output([compiler,"--version"],text=True),
              flags=FLAGS,source_hashes={str(p.relative_to(NATIVE)):sha(p) for p in sorted(NATIVE.rglob("*")) if p.is_file() and "__pycache__" not in p.parts},
              shadow_hashes={str(p.relative_to(s)):sha(p) for p in sorted(s.rglob("*")) if p.is_file()},commands=[],binaries={})
    for tool in TOOLS:
        cmd=[compiler,*FLAGS,"-o",str(out/tool),str(s/(tool+".cpp"))]
        subprocess.run(cmd,check=True,timeout=180);meta["commands"].append(cmd);meta["binaries"][tool]=sha(out/tool)
    (out/"build.json").write_text(json.dumps(meta,indent=2)+"\n")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);build(a.parse_args().out)
