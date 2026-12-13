#include "beam.hpp"
#include "latent.hpp"
#include "walk.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 8) throw invalid_argument("seed regs tries width options polish charge");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    if (!p.input.empty()) throw invalid_argument("latent bases are inferred from puzzles only");
    int tries = stoi(argv[3]), width = stoi(argv[4]), options = stoi(argv[5]), polish = stoi(argv[6]);
    double pressure = stod(argv[7]);
    if (tries <= 0 || width <= 0 || options <= 0) throw invalid_argument("budget");
    Products model(p);
    Graph best;
    int winner = -1, nodes = 0, attempts = model.coverage >= 4 ? tries : 1;
    int lower = 0;
    for (I x : p.targets) lower += find(p.starts.begin(),p.starts.end(),x) == p.starts.end();
    for (int j = 0; j <= attempts && lower; ++j) {
        if (j == attempts && !best.empty()) break;
        int v = array<int,6>{11,6,11,8,9,11}[j%6];
        auto hints = model.hints(rng, array<int,6>{8,0,14,5,10,3}[j%6],j);
        Builder build(p,rng,v,width,0,options,pressure*(.6+.7*rng.unit()), .16+.6*rng.unit());
        Graph g = build.run(j == attempts,hints);
        if (g.empty()) throw logic_error("no graph");
        int before = g.size();
        if (polish && j < attempts && (best.empty() || before <= int(best.size())+32)) {
            WalkStats stats;
            g = walk(p,g,rng,stats,polish,1100,1,3,10,1800,30);
        } else if (!rescue(p,g,rng,16000)) continue;
        if (!g.empty() && (best.empty() || g.size() < best.size())) {
            best = std::move(g);
            winner = j;
            nodes = before;
        }
        if (int(best.size()) == lower) break;
    }
    if (lower && best.empty()) throw runtime_error("no schedulable graph");
    p.write(best);
    cerr << "{\"try\":" << winner << ",\"coverage\":" << model.coverage
         << ",\"bases\":" << model.bases.size() << ",\"quality\":" << model.quality
         << ",\"raw_nodes\":" << nodes << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
