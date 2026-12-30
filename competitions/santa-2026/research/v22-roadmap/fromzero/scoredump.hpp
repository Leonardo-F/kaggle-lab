#pragma once
#include <cstdio>
#include <cstdlib>
#include "network.hpp"

namespace joint { namespace scoredump {
inline FILE* out() {
    static FILE* f = []() {
        const char* p = std::getenv("SANTA_SCORE_DUMP");
        if (!p || !*p) return static_cast<FILE*>(nullptr);
        return std::fopen(p, "a");
    }();
    return f;
}
inline void begin(int call) {
    FILE* f = out();
    if (f) std::fprintf(f, "@begin %d\n", call);
}
inline void candidate(long long size, double price) {
    FILE* f = out();
    if (f) std::fprintf(f, "@cand %lld %.6f\n", size, price);
}
inline void end(int call, long long size, double price) {
    FILE* f = out();
    if (f) std::fprintf(f, "@end %d %lld %.6f\n", call, size, price);
}
}}
