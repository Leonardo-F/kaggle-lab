#include "exclusion.hpp"
using namespace joint;

int main(int argc,char** argv) try {
    if (argc!=9) throw invalid_argument("seed regs epochs group pairs jumps restart pressure");
    Puzzle p(stoi(argv[2]));
    Random rng(stoull(argv[1]));
    auto seed=patch(p,p.input,{});
    ExclusionStats stats;
    if (stoi(argv[4])<=0) throw invalid_argument("group size");
    if (!seed.empty())
        seed=exclusion(p,seed,rng,stats,stoi(argv[3]),stoi(argv[4]),stoi(argv[5]),
                       stoi(argv[6]),stoi(argv[7]),stoi(argv[8]));
    p.write(seed);
    cerr << "{\"direct\":" << stats.direct << ",\"switches\":" << stats.switches
         << ",\"pairs\":" << stats.pairs << ",\"paired\":" << stats.paired
         << ",\"grouped\":" << stats.grouped << ",\"accepted\":" << stats.accepted
         << ",\"wins\":" << stats.wins << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
