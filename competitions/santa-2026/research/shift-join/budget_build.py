"""Build a research-only budget-instrumented V21 from the frozen original source."""
import argparse
import subprocess
from pathlib import Path
import probe as p

def build(out):
    source = p.ROOT/"research/v21/v21_triwalk_pro.cpp"
    p.require(p.sha(source)=="cc765ea673bb193a13d0a12ed2bc38d5f93d1b5b00e73aaacfcbc17cf51a0cdf", "original V21 drift")
    p.require(p.sha(p.LIB)=="becfa34d7260f94d0d98b3b8ebfc8f9a2ee9c94059e01a96b8f8a13b1968729b", "original compiler library drift")
    out.mkdir(parents=True)
    patched=out/"v21_budget.cpp"
    subprocess.run(["patch","--batch","--output",str(patched),str(source),str(p.HERE/"v21-budget.patch")],check=True)
    regsource=p.ROOT/"research/v21/reg_compiler.cpp"
    p.require(p.sha(regsource)=="f62c1b60e76697eea5de08e0a5151573781e323bd8921d236708d3d48b7b58da","original regc source drift")
    regpatched=out/"reg_compiler_budget.cpp"
    subprocess.run(["patch","--batch","--output",str(regpatched),str(regsource),str(p.HERE/"regc-budget.patch")],check=True)
    lib=out/"libreg_compiler.so"
    subprocess.run(["g++","-O3","-std=c++17","-fPIC","-shared",str(regpatched),"-o",str(lib)],check=True)
    print("bounded regc",p.sha(lib))
    binary=out/"v21_budget"
    subprocess.run(["g++","-O3","-std=c++20",str(patched),"-L",str(out),"-lreg_compiler","-Wl,-rpath,$ORIGIN","-o",str(binary)],check=True)
    print("bounded V21",p.sha(binary))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);build(a.parse_args().out)
