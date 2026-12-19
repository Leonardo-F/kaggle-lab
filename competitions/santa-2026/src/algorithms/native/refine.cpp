#include "refine.hpp"
#include "walk.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc!=10) throw invalid_argument("seed regs attempts width options polish pressure mode span");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    if (!p.input.empty()) throw invalid_argument("expected only the puzzle");
    int attempts=stoi(argv[3]), width=stoi(argv[4]), options=stoi(argv[5]), polish=stoi(argv[6]);
    double pressure=stod(argv[7]);
    int mode=stoi(argv[8]), span=stoi(argv[9]);
    if (attempts<1 || width<1 || options<1 || span<0) throw invalid_argument("budget");
    int lower=0;
    for (I t:p.targets) lower+=find(p.starts.begin(),p.starts.end(),t)==p.starts.end();
    Graph best;
    int winner=-1, nodes=0, rejected=0, type=-1;
    for (int j=0;j<attempts && lower;++j) {
        int v=array<int,8>{0,2,3,4,2,0,5,3}[j%8];
        if ((mode&16) && (j%3==1 || !rng(4))) v=6+rng(8);
        Orchard search(p,rng,v,width,options,pressure*(.55+.9*rng.unit()),
                       .16+.63*rng.unit(),mode,span);
        Graph g=search.run();
        if (g.empty()) throw logic_error("empty graph");
        int raw=g.size();
        bool legal=rescue(p,g,rng,16500);
        if (polish && (best.empty() || raw<=int(best.size())+20)) {
            WalkStats metrics;
            g=walk(p,g,rng,metrics,polish,1120,1,3,12,3500,35);
            legal=!g.empty();
        }
        if (!legal) { ++rejected; continue; }
        if (best.empty() || g.size()<best.size()) {
            best=std::move(g);
            winner=j;
            nodes=raw;
            type=v;
        }
        if (int(best.size())==lower) break;
    }
    if (best.empty() && lower) {
        best=Builder(p,rng,6,width,0,1,0,0).run(true);
        if (!rescue(p,best,rng,50000)) throw runtime_error("fallback");
    }
    p.write(best);
    cerr << "{\"try\":" << winner << ",\"raw_nodes\":" << nodes
         << ",\"flavor\":" << type << ",\"rejected\":" << rejected << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
