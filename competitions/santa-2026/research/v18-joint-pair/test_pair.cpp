#include "pair.hpp"
using namespace joint;
int main() {
    setenv("SANTA_PAIR_ORIGINALS","23 29",1);
    istringstream input("100 3 2 0 1 3 7 23 29");
    Puzzle p(48,input);
    // Original witnesses construct disjoint intermediate values.
    Graph x{{21,3,7,'*'},{22,21,1,'+'},{23,22,1,'+'}};
    Graph y{{28,7,4,'*'},{29,28,1,'+'}}; // Missing 4: reject.
    assert(!paired::merge(p,p.starts,23,29,x,y).ok);
    y={{8,7,1,'+'},{28,7,21,'+'},{29,28,1,'+'}};
    auto invalid=paired::merge(p,p.starts,23,29,{},y);
    assert(!invalid.ok);
    // Two legal plans reuse 21; dead 8 is removed before commit.
    auto u=paired::merge(p,p.starts,23,29,x,y);
    assert(u.ok && u.g.size()==5 && u.shared==vector<I>{21});
    // A less expensive shared recipe for 23 makes both targets with 4 values.
    Graph alt{{21,3,7,'*'},{24,21,3,'+'},{23,24,1,'-'}};
    // Overlap retains the first recipe without requiring second's duplicate inputs.
    Graph w{{14,7,7,'+'},{21,14,7,'+'},{28,21,7,'+'},{29,28,1,'+'}};
    auto z=paired::merge(p,p.starts,23,29,alt,w);
    assert(z.ok && z.g.size()==5 && z.shared==vector<I>{21});
    vector<Graph> keep;
    for(int i=1;i<=6;++i){Graph g;for(int j=0;j<i;++j)g.push_back({10+i+j,1,1,'+'});paired::observe(keep,g);}
    assert(keep.size()==4 && keep.front().size()==1 && keep.back().size()==4);
    cout<<"pair merge tests passed\n";
}
