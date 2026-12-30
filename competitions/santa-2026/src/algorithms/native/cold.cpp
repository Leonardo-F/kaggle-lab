// Only the puzzle is accepted as input, never any previous program.
#include "beam.hpp"
#include "walk.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 9) throw invalid_argument("seed regs tries width shortlist polish variant pressure");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    if (!p.input.empty()) throw invalid_argument("cold constructor does not read answers");
    int attempts = stoi(argv[3]), width = stoi(argv[4]), options = stoi(argv[5]);
    int polish = stoi(argv[6]), variant = stoi(argv[7]);
    double age = stod(argv[8]);
    if (attempts < 1 || width < 1 || options < 1) throw invalid_argument("budget");
    Graph best;
    int winner = -1, raw = 0, raw_min = 0, rejected = 0;
    int covered = 0;
    for (I x : p.targets) covered += find(p.starts.begin(),p.starts.end(),x) != p.starts.end();
    int lower = int(p.targets.size()) - covered;
    for (int j = 0; j <= attempts && lower > 0; ++j) {
        if (j == attempts && !best.empty()) break;
        int v = (j+variant)%6 + (variant >= 6 ? 6 : 0);
        int window = v == 4 ? max(10,p.regs - 4) : 0;
        if (v >= 6 && j == attempts-1 && best.empty()) window = max(10,2*p.regs);
        auto graph = Builder(p,rng,v,width,window,options,age*(.55+.9*rng.unit()),
                             .14+.55*rng.unit()).run(j == attempts);
        if (graph.empty()) throw logic_error("empty construction");
        bool legal = rescue(p,graph,rng,12000);
        if (legal && (!raw_min || int(graph.size()) < raw_min)) raw_min = graph.size();
        int before = graph.size();
        if (polish && j < attempts && (best.empty() || before <= int(best.size()) + 34)) {
            WalkStats stats;
            graph = walk(p,graph,rng,stats,polish,1100,1,3,12,1600,35);
            legal = !graph.empty();
        }
        if (!legal) {
            ++rejected;
            continue;
        }
        if (best.empty() || graph.size() < best.size()) {
            best = std::move(graph);
            winner = j;
            raw = before;
        }
        if (int(best.size()) == lower) break;
    }
    if (best.empty() && lower) throw runtime_error("no feasible program");
    p.write(best);
    cerr << "{\"try\":" << winner << ",\"raw_nodes\":" << raw
         << ",\"raw_schedulable\":" << raw_min << ",\"rejected\":" << rejected << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
