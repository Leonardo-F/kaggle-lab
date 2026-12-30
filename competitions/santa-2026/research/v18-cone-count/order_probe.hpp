#pragma once
#include "network.hpp"
#include <iomanip>
#include <sstream>

namespace joint::order_probe {
inline bool tracing() { static bool yes=getenv("SANTA_ORDER_TRACE")!=nullptr; return yes; }
inline int mode(const char* name) {
    const char* s=getenv(name);
    if (!s || string(s)=="native") return 0;
    if (string(s)=="left") return 1;
    if (string(s)=="right") return 2;
    throw logic_error("unknown order mode");
}
// A tagged draw calls Random exactly once, and does not change its state.
// Log the state separately from the result so swapped assignment is observable.
inline double unit(Random& rng,const char* tag) {
    auto before=rng.state;
    double value=rng.unit();
    if (tracing()) {
        ostringstream line;
        line << "@draw " << tag << " " << before << " " << rng.state
             << " " << setprecision(17) << value;
        cerr << line.str() << '\n';
    }
    return value;
}
inline int pick(Random& rng,int n,const char* tag) {
    auto before=rng.state;
    int value=rng(n);
    if (tracing()) cerr << "@draw " << tag << " " << before << " " << rng.state
                       << " " << value << '\n';
    return value;
}
inline void attempt(int j) { if(tracing()) cerr << "@start " << j << '\n'; }
inline void parameters(double pressure,double temp,double slope,uint64_t state) {
    if(tracing()) {
        ostringstream line;
        line << setprecision(17) << "@params " << pressure << " " << temp << " " << slope << " " << state;
        cerr << line.str() << '\n';
    }
}
inline void append(Step e) {
    if(tracing()) cerr << "@append " << e.v << " " << e.op << " " << e.a << " " << e.b << '\n';
}
inline void pre_rescue(const Graph& g,uint64_t state) {
    if(tracing()) cerr << "@rescue " << g.size() << " " << state << '\n';
}
}
