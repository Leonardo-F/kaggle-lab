#pragma once
#include "network.hpp"

namespace joint {
// Moving a vertex earlier drags its prerequisites in the crossed interval;
// moving later drags the dependent instructions. Both stable partitions
// preserve the DAG. Occasionally merge two whole subsequences by exact DP.
class Relocate {
    const Network& net;
    int r, words;
    vector<int> uses, initial, prices, buffer;
    vector<uint64_t> before, after;
    int seeds = 0;
    int evaluate(const vector<int>& seq, int& peak) {
        copy(initial.begin(), initial.end(), uses.begin());
        int live = seeds, score = 0;
        peak = 0;
        for (int k : seq) {
            const auto& v = net.v[k];
            live -= --uses[v.a] == 0;
            if (v.a != v.b) live -= --uses[v.b] == 0;
            peak = max(peak, live+1);
            score += prices[live+1];
            live += v.users > 0;
        }
        return score + 400 * max(0, peak-r);
    }

    void change(vector<int>& seq, int from, int to) {
        int x = seq[from];
        const uint64_t* mask = &(from > to ? before : after)[x*words];
        int l = min(from,to), h = max(from,to);
        int a = l, b = h;
        for (int i = l; i <= h; ++i) {
            int v = seq[i];
            bool related = (mask[v/64] >> (v%64)) & 1;
            if (related == (from > to)) seq[a++] = v;
            else buffer[b--] = v;
        }
        for (int i = a; i <= h; ++i) seq[i] = buffer[h+a-i];
    }
public:
    Relocate(const Network& g, int reg) : net(g), r(reg), words((net.n+63)/64),
        uses(net.n), initial(net.n), prices(net.n+2), buffer(net.n),
        before(net.n*words), after(net.n*words) {
        for (int j = 0; j < net.n; ++j) {
            initial[j] = net.v[j].users;
            seeds += j < net.s && initial[j] > 0;
            before[j*words + j/64] |= uint64_t(1) << (j%64);
            after[j*words + j/64] |= uint64_t(1) << (j%64);
            if (j < net.s) continue;
            for (int i = 0; i < words; ++i)
                before[j*words+i] |= before[net.v[j].a*words+i] | before[net.v[j].b*words+i];
        }
        for (int j = net.n-1; j >= net.s; --j) {
            for (int i = 0; i < words; ++i) {
                after[net.v[j].a*words+i] |= after[j*words+i];
                after[net.v[j].b*words+i] |= after[j*words+i];
            }
        }
        for (int j = 0; j <= net.n+1; ++j) {
            int x = max(0, j-r+5), y = max(0, j-r);
            prices[j] = min(j, r) + 4*x*x + 50*y*y;
        }
    }
    bool run(vector<int>& order, Random& rng, int iterations) {
        int peak, n = order.size();
        int best = evaluate(order,peak);
        if (peak <= r) return true;
        if (n < 2 || iterations <= 0) return false;
        vector<int> seq = order, trial(n);
        OrderSearch dp(net, r);
        int score = best;
        const int period = min(16000,iterations);
        for (int j = 0; j < iterations; ++j) {
            int t = j%period;
            if (t == 0) { seq = order; score = best; }
            trial = seq;
            if (j%163 == 0) {
                if (dp.improve(trial, rng, 1+rng(18), rng(5)==0)) {
                    order.swap(trial);
                    return true;
                }
            } else {
                int a = rng(n), b = rng(n);
                if (rng(2)) b = clamp(a + rng(39)-19,0,n-1);
                if (a == b) continue;
                change(trial,a,b);
            }
            int value = evaluate(trial,peak);
            if (peak <= r) {
                order.swap(trial);
                return true;
            }
            if (value <= best) {
                order = trial;
                best = value;
            }
            double time_left = 1.-double(t)/period;
            double temp = 3. + (j/period%2 ? 390. : 135.) * time_left*time_left;
            if (value <= score || rng.unit() < exp((score-value)/temp)) {
                seq.swap(trial);
                score = value;
            }
        }
        return false;
    }
};

inline bool rescue(const Puzzle& p, Graph& g, Random& rng, int iterations) {
    Network net(p,g);
    auto order = net.topo();
    if (!OrderSearch(net,p.regs).arrange(order,rng,20) &&
        !Relocate(net,p.regs).run(order,rng,iterations)) return false;
    g = net.export_order(order);
    return true;
}
} // namespace joint
