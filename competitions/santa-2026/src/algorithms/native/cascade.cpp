#include "cascade.hpp"
using namespace joint;

int main(int argc, char** argv) try {
    if (argc != 11) throw invalid_argument("seed regs epochs steps width victims slack margin anneal restart");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    auto g = patch(p,p.input,{});
    CascadeStats counts;
    if (!g.empty()) g = cascade(p,g,rng,counts,stoi(argv[3]),stoi(argv[4]),stoi(argv[5]),
                                 stoi(argv[6]),stoi(argv[7]),stoi(argv[8]),stoi(argv[9]),stoi(argv[10]));
    p.write(g);
    cerr << "{\"cuts\":" << counts.cuts << ",\"reached\":" << counts.reached
         << ",\"swaps\":" << counts.swaps << ",\"joint\":" << counts.joint
         << ",\"multi\":" << counts.multi << ",\"decreased\":" << counts.decreased
         << ",\"lower\":" << counts.lower << ",\"saved\":" << counts.saved << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
