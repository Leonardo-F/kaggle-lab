#include "walk.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 10) throw invalid_argument("seed regs epochs steps slack width margin anneal restart");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    Graph g = patch(p,p.input,{});
    WalkStats counts;
    if (!g.empty()) {
        g = walk(p,g,rng,counts,stoi(argv[3]),stoi(argv[4]),stoi(argv[5]),
                 stoi(argv[6]),stoi(argv[7]),stoi(argv[8]),stoi(argv[9]));
    }
    p.write(g);
    cerr << "{\"changed\":" << counts.changed << ",\"uphill\":" << counts.uphill
         << ",\"downhill\":" << counts.downhill << ",\"triple\":" << counts.triple
         << ",\"deleted\":" << counts.deleted << ",\"lower\":" << counts.lower
         << ",\"certified\":" << counts.certified << ",\"rescue_calls\":" << counts.rescue_calls
         << ",\"rescued\":" << counts.rescued << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
