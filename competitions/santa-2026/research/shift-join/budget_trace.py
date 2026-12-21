"""Diagnostic-only trace build of ORIGINAL v21; no optimizer or budget changes."""
import argparse
import re
import subprocess
from pathlib import Path
import probe as p

SCOPE = r'''
// Diagnostic scope: logs long calls and any crossing of the existing deadline.
struct BudgetTrace {
    const char* label;
    double deadline, begin;
    BudgetTrace(const char* name, double dl): label(name), deadline(dl), begin(now_sec()) {}
    ~BudgetTrace() {
        double end = now_sec();
        if (end - begin >= 0.20 || (begin < deadline && end >= deadline))
            std::fprintf(stderr, "BUDGET_TRACE %s begin=%.9f end=%.9f elapsed=%.9f deadline=%.9f crossed=%d\n",
                         label, begin, end, end-begin, deadline, int(begin < deadline && end >= deadline));
    }
};
'''
FUNCTIONS = ("rebuildMove", "backwardBeamForX", "multiExitConeMove", "sharedHubCascadeMove",
             "schedule", "compileCurrentScWithRegc", "buildKAndS1", "loadSet", "rebuildPairs", "onState", "regRescueWalk")

def build(out):
    src = (p.ROOT/"research/v21/v21_triwalk_pro.cpp").read_text()
    assert p.sha(p.ROOT/"research/v21/v21_triwalk_pro.cpp") == "cc765ea673bb193a13d0a12ed2bc38d5f93d1b5b00e73aaacfcbc17cf51a0cdf"
    pos = src.index("static inline int bitlen64")
    src = src[:pos] + SCOPE + src[pos:]
    for name in FUNCTIONS:
        pat = r"(\n    (?:bool|void) " + name + r"\([^{}]*?\)\s*\{)"
        src, n = re.subn(pat, r'\1' + f'\n        BudgetTrace bt("{name}", runDeadline);', src)
        assert n == 1, (name,n)
    old = "if (t - t0 > secs) break;"
    assert src.count(old)==1
    src = src.replace(old, '''if (t - t0 > secs) {
                    std::fprintf(stderr, "BUDGET_TRACE core_stop it=%lld now=%.9f start=%.9f secs=%.9f deadline=%.9f\\n",
                                 (long long)it,t,t0,secs,runDeadline);
                    break;
                }''')
    old = "if (now_sec() >= runDeadline) break;\n                if (pt.used"
    assert src.count(old)==1
    src = src.replace(old, '''if (now_sec() >= runDeadline) {
                    std::fprintf(stderr, "BUDGET_TRACE after_rebuild_stop now=%.9f deadline=%.9f\\n", now_sec(),runDeadline);
                    break;
                }
                if (pt.used''')
    out.mkdir(parents=True, exist_ok=True)
    source=out/"trace.cpp";source.write_text(src)
    subprocess.run(["g++","-O3","-std=c++20",str(source),"-L",str(p.LIB.parent),"-lreg_compiler","-Wl,-rpath,@loader_path","-o",str(out/"v21_trace")],check=True)
    print("trace binary",p.sha(out/"v21_trace"))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);build(a.parse_args().out)
