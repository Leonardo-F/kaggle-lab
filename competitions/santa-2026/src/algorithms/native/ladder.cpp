#include "ladder.hpp"
#include "beam.hpp"
#include "walk.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 9) throw invalid_argument("seed regs tries width options polish charge mode");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    if (!p.input.empty()) throw invalid_argument("expected only a puzzle");
    int tries=stoi(argv[3]), width=stoi(argv[4]), options=stoi(argv[5]), polish=stoi(argv[6]);
    double pressure=stod(argv[7]);
    int mode=stoi(argv[8]);
    if (tries<=0 || width<=0 || options<=0) throw invalid_argument("budget");
    Products model(p);
    Ladder links(p,model);
    int attempts = (mode&16) || max(links.coverage,model.coverage)>=4 ? tries : min(4,tries);
    Graph best;
    int winner=-1, nodes=0, inner=0;
    int lower=0;
    for (I x:p.targets) lower+=find(p.starts.begin(),p.starts.end(),x)==p.starts.end();
    for (int j=0; j<=attempts && lower; ++j) {
        if (j==attempts && !best.empty()) break;
        auto hints=links.draw(rng,j,mode);
        int v=array<int,7>{11,6,11,11,8,9,7}[j%7];
        Builder b(p,rng,v,width,0,options,pressure*(.45+rng.unit()), .18+.64*rng.unit());
        auto g=b.run(j==attempts,hints);
        if (g.empty()) throw logic_error("empty graph");
        int before=g.size();
        if (polish && j<attempts && (best.empty() || before<=int(best.size())+34)) {
            ++inner;
            WalkStats counts;
            g=walk(p,g,rng,counts,polish,1060,1,4,10,2200,32);
        } else if (!rescue(p,g,rng,18500)) continue;
        if (!g.empty() && (best.empty() || g.size()<best.size())) {
            winner=j; nodes=before;
            best=std::move(g);
        }
        if (int(best.size())==lower) break;
    }
    if (lower && best.empty()) throw runtime_error("no legal solution");
    p.write(best);
    cerr << "{\"coverage\":" << links.coverage << ",\"strength\":" << links.strength
         << ",\"ladder_length\":" << links.chain.size() << ",\"polished\":" << inner
         << ",\"try\":" << winner << ",\"raw_nodes\":" << nodes << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
