// On mixed puzzles, fit products outside the most common decimal scale.
// Try both orderings. Every factor and every target must still be computed.
#include "ladder.hpp"
#include "refine.hpp"
#include "walk.hpp"
using namespace joint;

int main(int argc,char** argv) try {
    if (argc!=10) throw invalid_argument("seed regs tries width shortlist polish pressure mode pairs");
    uint64_t initial=stoull(argv[1]);
    Puzzle p(stoi(argv[2]));
    if (!p.input.empty()) throw invalid_argument("expected only a puzzle");
    int tries=stoi(argv[3]),width=stoi(argv[4]),options=stoi(argv[5]),polish=stoi(argv[6]);
    double pressure=stod(argv[7]);
    int mode=stoi(argv[8]),span=stoi(argv[9]);
    if (tries<=0 || width<=0 || options<=0 || span<0) throw invalid_argument("budget");
    array<int,20> freq{};
    for (I v:p.targets) ++freq[to_string(v).size()];
    int scale=max_element(freq.begin(),freq.end())-freq.begin();
    Puzzle sparse=p;
    sparse.targets.clear();
    for (I v:p.targets) if (int(to_string(v).size())!=scale) sparse.targets.push_back(v);
    Products full(p), focus(sparse);
    Ladder first(p,full),second(sparse,focus);
    Graph best;
    int lower=0, winner=-1, before=0, rawMin=0, inside=0;
    for (I x:p.targets) lower+=find(p.starts.begin(),p.starts.end(),x)==p.starts.end();
    for (int j=0;j<tries && lower;++j) {
        // An attempt receives the same construction stream regardless of
        // whether the optional walk after construction is enabled.
        Random rng(initial+0x9e3779b97f4a7c15ULL*uint64_t(j));
        bool filtered=j%4==0 || (j%4==1 && focus.coverage>2);
        vector<I> hints;
        if (j%5==3) hints=(filtered ? focus : full).hints(rng,2+rng(13),j);
        else hints=(filtered ? second : first).draw(rng,j,15);
        int v=array<int,7>{5,0,5,2,3,5,0}[j%7];
        if (mode&16 && j%6==2) v=6+rng(8);
        bool early=j%3==0 || j%11==1;
        int policy=(j%3==2 ? mode : mode&~8);
        Orchard search(p,rng,v,width,options,pressure*(.44+1.03*rng.unit()),
                       .14+.62*rng.unit(),policy,span);
        Graph g=search.run(hints,early ? sparse.targets : vector<I>{});
        if (g.empty()) throw logic_error("empty graph");
        int n=g.size();
        bool ok=rescue(p,g,rng,13000);
        if (ok && (!rawMin || n<rawMin)) rawMin=n;
        if (polish && (best.empty() || n<=int(best.size())+28)) {
            WalkStats log;
            g=walk(p,g,rng,log,polish,1100,1,4,12,2300,35);
            ++inside;
            ok=!g.empty();
        }
        if (ok && (best.empty() || g.size()<best.size())) {
            before=n;
            best=std::move(g);
            winner=j;
        }
        if (int(best.size())==lower) break;
    }
    if (lower && best.empty()) {
        Random rng(initial);
        best=Builder(p,rng,6,width,0,1,0,0).run(true);
        if (!rescue(p,best,rng,50000)) throw runtime_error("fallback");
    }
    p.write(best);
    cerr << "{\"digits\":" << scale << ",\"band\":" << freq[scale] << ",\"try\":" << winner
         << ",\"polished\":" << inside << ",\"raw_nodes\":" << before
         << ",\"raw_schedulable\":" << rawMin << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
