"""Research-only native builds; keep production source and build manifest unchanged."""
from pathlib import Path
import argparse,json,os,shutil,subprocess,hashlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
NATIVE=ROOT/"src/algorithms/native"
TOOLS=("refine","bands","ladder")
FLAGS=("-O3","-std=c++17")
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def edit(p, old, new):
    s=p.read_text()
    if s.count(old)!=1: raise ValueError((str(p),old,s.count(old)))
    p.write_text(s.replace(old,new))

# Exact source locations, not inferred after observing scores.
CONSTRUCTORS={
    "refine":('Orchard search(p,rng,v,width,options,pressure*(.55+.9*rng.unit()),\n                       .16+.63*rng.unit(),mode,span);',
               'Orchard search(p,rng,v,width,options,AGE,TEMP,mode,span);',
               'pressure*(.55+.9*DRAW)', '.16+.63*DRAW',
               'for (int j=0;j<attempts && lower;++j) {', 'rescue(p,g,rng,16500)'),
    "bands":('Orchard search(p,rng,v,width,options,pressure*(.44+1.03*rng.unit()),\n                       .14+.62*rng.unit(),policy,span);',
             'Orchard search(p,rng,v,width,options,AGE,TEMP,policy,span);',
             'pressure*(.44+1.03*DRAW)', '.14+.62*DRAW',
             'for (int j=0;j<tries && lower;++j) {', 'rescue(p,g,rng,13000)'),
    "ladder":('Builder b(p,rng,v,width,0,options,pressure*(.45+rng.unit()), .18+.64*rng.unit());',
              'Builder b(p,rng,v,width,0,options,AGE,TEMP);',
              'pressure*(.45+DRAW)', '.18+.64*DRAW',
              'if (j==attempts && !best.empty()) break;', 'rescue(p,g,rng,18500)'),
}
def order_sources(shadow,probe):
    """Explicit draw order right on the canonical cloud build; probe also supports native/left."""
    if probe:
        shutil.copy(HERE/"order_probe.hpp",shadow/"order_probe.hpp")
        edit(shadow/"beam.hpp",'#include "shelf.hpp"','#include "shelf.hpp"\n#include "order_probe.hpp"')
        edit(shadow/"beam.hpp",'        g.push_back(e);\n        last[e.v]', '        order_probe::append(e);\n        g.push_back(e);\n        last[e.v]')
        edit(shadow/"beam.hpp",'        for (I x : pool) last[x] = 0;', '        order_probe::parameters(pressure,noise,slope,rng.state);\n        for (I x : pool) last[x] = 0;')
        edit(shadow/"arrange.hpp",'#include "network.hpp"','#include "network.hpp"\n#include "order_probe.hpp"')
        edit(shadow/"arrange.hpp",'    Network net(p,g);','    order_probe::pre_rescue(g,rng.state);\n    Network net(p,g);')
    for tool,(old,call,age,temp,loop,rescue) in CONSTRUCTORS.items():
        p=shadow/(tool+".cpp")
        if probe:
            edit(p,loop,loop+'\n        order_probe::attempt(j);')
            age=age.replace("DRAW",'order_probe::unit(rng,"constructor.pressure")')
            temp=temp.replace("DRAW",'order_probe::unit(rng,"constructor.noise")')
            new=f'''int order_mode=order_probe::mode("SANTA_CONSTRUCTOR_ORDER");
        double age_arg=0, temp_arg=0;
        if (order_mode==1) {{ age_arg={age}; temp_arg={temp}; }}
        if (order_mode==2) {{ temp_arg={temp}; age_arg={age}; }}
        '''+call.replace("AGE",f"(order_mode==0 ? {age} : age_arg)").replace("TEMP",f"(order_mode==0 ? {temp} : temp_arg)")
        else:
            # On tested GCC the right argument is evaluated first. Explicitly
            # bind both draw results, no implementation-defined argument order.
            age=age.replace("DRAW","rng.unit()");temp=temp.replace("DRAW","rng.unit()")
            new=f"double temp_arg={temp};\n        double age_arg={age};\n        "+call.replace("AGE","age_arg").replace("TEMP","temp_arg")
        edit(p,old,new)
    old="if (dp.improve(trial, rng, 1+rng(18), rng(5)==0)) {"
    if probe:
        new='''int order_mode=order_probe::mode("SANTA_RESCUE_ORDER");
                int block=0; bool mode=false;
                if (order_mode==1) { block=1+order_probe::pick(rng,18,"rescue.block"); mode=order_probe::pick(rng,5,"rescue.mode")==0; }
                if (order_mode==2) { mode=order_probe::pick(rng,5,"rescue.mode")==0; block=1+order_probe::pick(rng,18,"rescue.block"); }
                if (dp.improve(trial, rng,
                    order_mode==0 ? 1+order_probe::pick(rng,18,"rescue.block") : block,
                    order_mode==0 ? order_probe::pick(rng,5,"rescue.mode")==0 : mode)) {'''
    else:
        new='''bool mode=rng(5)==0;
                int block=1+rng(18);
                if (dp.improve(trial, rng, block, mode)) {'''
    edit(shadow/"arrange.hpp",old,new)

def build(out,variant,tools=TOOLS):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    shadow=out/"native"
    shutil.copytree(NATIVE,shadow,ignore=shutil.ignore_patterns("__pycache__"))
    if variant in ("probe","right","prototype"):
        order_sources(shadow,variant=="probe")
    if variant=="prototype":
        from prototype import patch
        patch(shadow)
    compiler=shutil.which(os.environ.get("SANTA_CXX","g++"))
    if not compiler:raise RuntimeError("missing compiler")
    compiler=str(Path(compiler).resolve())
    meta=dict(variant=variant,compiler=compiler,version=subprocess.check_output([compiler,"--version"],text=True),
       flags=FLAGS,source_hashes={str(p.relative_to(NATIVE)):sha(p) for p in sorted(NATIVE.rglob("*")) if p.is_file() and "__pycache__" not in p.parts},
       shadow_hashes={str(p.relative_to(shadow)):sha(p) for p in sorted(shadow.rglob("*")) if p.is_file()},
       commands=[],binaries={})
    for tool in tools:
        stem="fractional_graph" if tool=="bloom" else tool
        extra=["-DINDEX_MODE=2","-DFRACTION_MODE=0"] if tool=="bloom" else []
        cmd=[compiler,*FLAGS,*extra,"-o",str(out/tool),str(shadow/(stem+".cpp"))]
        subprocess.run(cmd,check=True,timeout=180)
        meta["commands"].append(cmd);meta["binaries"][tool]=sha(out/tool)
    (out/"build.json").write_text(json.dumps(meta,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("variant",choices=["plain","probe","right","prototype"])
    p.add_argument("out",type=Path);p.add_argument("--bloom",action="store_true")
    a=p.parse_args();build(a.out,a.variant,(*TOOLS,"bloom") if a.bloom else TOOLS)
