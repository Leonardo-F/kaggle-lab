#include "cone.hpp"
#include <cassert>
using namespace joint;
int main(){
    setenv("SANTA_ORIGINAL_TARGETS","30 60",1);
    istringstream input("1000 2 2 0 2 3 30 60");
    Puzzle p(48,input);
    Graph prefix={{5,2,3,'+'},{10,5,2,'*'},{30,10,3,'*'},{15,5,3,'*'},{45,15,3,'*'}};
    Graph old={{60,45,15,'+'}};
    // A two-step local path adds only 6 to the original cone, instead of
    // pulling 15 and 45 into it. No restriction to equal local length.
    Graph alternative={{6,2,3,'*'},{60,10,6,'*'}};
    cone_count::Selector s;
    s.prepare(p,prefix,60,false);
    s.observe(old);s.observe(alternative);
    setenv("SANTA_CONE_ARM","A",1);
    assert(s.choose(old).size()==1);
    setenv("SANTA_CONE_ARM","B",1);
    assert(s.choose(old).size()==2);
    // Non-original hints must not use this metric.
    s.prepare(p,prefix,60,true);s.observe(alternative);
    assert(s.choose(old).size()==1);
}
