#include "reconnect_single.hpp"
using namespace joint;

int main(int argc,char** argv) try {
    if (argc!=10) throw invalid_argument("seed regs trials width mode roots slack polish restart");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    ReconnectStats counts;
    auto seed=patch(p,p.input,{});
    if (stoi(argv[4])<=0 || stoi(argv[6])<=0 || stoi(argv[7])<0) throw invalid_argument("budget");
    if (!seed.empty())
        seed=reconnect(p,seed,rng,counts,stoi(argv[3]),stoi(argv[4]),stoi(argv[5]),stoi(argv[6]),
                       stoi(argv[7]),stoi(argv[8]),stoi(argv[9]));
    p.write(seed);
    cerr << "{\"cuts\":" << counts.cuts << ",\"multi\":" << counts.multi
         << ",\"proposals\":" << counts.proposals << ",\"accepted\":" << counts.accepted
         << ",\"uphill\":" << counts.uphill << ",\"wins\":" << counts.wins << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
