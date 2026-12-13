// Reorder an explicit candidate without changing its arithmetic edges.
#include "arrange.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 4) throw invalid_argument("seed regs iterations");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    Graph g = patch(p,p.input,{});
    if (g.empty() && !p.input.empty()) throw invalid_argument("invalid seed");
    int before = Network(p,g).peak(Network(p,g).topo());
    bool ok = rescue(p,g,rng,stoi(argv[3]));
    p.write(ok ? g : Graph{});
    cerr << "{\"peak\":" << before << ",\"scheduled\":" << ok << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
