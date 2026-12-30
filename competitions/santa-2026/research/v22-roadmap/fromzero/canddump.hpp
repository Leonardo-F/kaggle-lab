#pragma once
#include <cstdio>
#include <cstdlib>
#include "network.hpp"

namespace joint { namespace canddump {
// One file per native invocation (SANTA_CAND_DUMP); append all legal attempt
// graphs so a Python oracle can compare the old node-count ranking with the
// compiled (scheduled) program length without touching the search path.
inline FILE* out() {
    static FILE* f = []() {
        const char* p = std::getenv("SANTA_CAND_DUMP");
        if (!p || !*p) return static_cast<FILE*>(nullptr);
        return std::fopen(p, "a");
    }();
    return f;
}
inline void dump(int attempt, const Graph& g) {
    FILE* f = out();
    if (!f) return;
    std::fprintf(f, "@cand %d %zu", attempt, g.size());
    for (const auto& e : g)
        std::fprintf(f, " %lld %c %lld %lld", (long long)e.v, e.op,
                     (long long)e.a, (long long)e.b);
    std::fputc('\n', f);
    std::fflush(f);
}
}}  // namespace joint::canddump
