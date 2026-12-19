#pragma once
#include "network.hpp"

namespace joint {
// Index A and F(A) where F is one legal instruction. Lookup is also used
// backwards: if v = x + y, any two of v,x,y identify the third.
class Shelf {
    struct Slot { I value = 0; int idx = -1; };
    vector<Slot> slots;
    size_t mask;
    size_t home(I v) const {
        uint64_t h = v * 0x9e3779b97f4a7c15ULL;
        return (h ^ (h >> 32)) & mask;
    }
    void add(I v, I x, I y, char op) {
        size_t j = home(v);
        while (slots[j].value) {
            if (slots[j].value == v) return;
            j = (j + 1) & mask;
        }
        slots[j] = {v, int(d.size())};
        d.push_back({v, x, y, op});
    }
public:
    I limit;
    int n;
    vector<Step> d;
    Shelf(const vector<I>& base, I L) : limit(L), n(base.size()) {
        size_t len = 16;
        while (len < 4 * base.size() * (base.size() + 1)) len *= 2;
        slots.resize(len);
        mask = len - 1;
        d.reserve(2 * n * (n + 1));
        for (I x : base) add(x, 0, 0, 0);
        n = d.size();
        for (int i = 0; i < n; ++i) for (int j = 0; j <= i; ++j) {
            I x = d[i].v, y = d[j].v;
            if (x < y) swap(x,y);
            if (x <= L - y) add(x+y, x, y, '+');
            if (x > y) add(x-y, x, y, '-');
            if (Wide(x) * y <= L) add(x*y, x, y, '*');
            if (!(x % y)) add(x/y, x, y, '/');
        }
    }
    int find(I v) const {
        size_t j = home(v);
        while (slots[j].value) {
            if (slots[j].value == v) return slots[j].idx;
            j = (j + 1) & mask;
        }
        return -1;
    }
    int cost(int i) const { return i < 0 ? 2 : (i >= n); }
    void amend(Graph& g, int i) const { if (i >= n) g.push_back(d[i]); }

    // Enumerate legal values of the missing argument. The callback may
    // terminate the loop. No materialised product ever exceeds the limit.
    template<class F> bool inverse(I v, I x, F&& f) const {
        if (x == v) return false;
        if (x < v && f(v-x, Step{v, x, v-x, '+'})) return true;
        if (x > v && x-v != v && f(x-v, Step{v, x, x-v, '-'})) return true;
        if (x <= limit-v && f(v+x, Step{v, v+x, x, '-'})) return true;
        if (x > 1 && !(v%x) && f(v/x, Step{v, x, v/x, '*'})) return true;
        if (x > v && !(x%v) && x/v != v && f(x/v, Step{v, x, x/v, '/'})) return true;
        if (x > 1 && Wide(x)*v <= limit && f(x*v, Step{v, x*v, x, '/'})) return true;
        return false;
    }

    template<class F> bool join(I v, int begin, int end, F&& accept) const {
        for (int i = begin; i < end; ++i) {
            if (inverse(v, d[i].v, [&](I y, Step e) {
                int j = find(y);
                if (j < 0) return false;
                return accept(i,j,e);
            })) return true;
        }
        return false;
    }
    // An expression with two operations is either a pair joined to a base
    // value or the same pair used twice. Lookup first to avoid redundant work.
    bool two(I x, Graph& sub) const {
        int id = find(x);
        if (id >= 0) {
            amend(sub, id);
            return true;
        }
        if (!(x&1)) {
            int half = find(x/2);
            if (half >= 0) {
                amend(sub, half);
                sub.push_back({x, x/2, x/2, '+'});
                return true;
            }
        }
        I a = I(sqrt(double(x)) + .5);
        if (a*a == x && find(a) >= 0) {
            amend(sub, find(a));
            sub.push_back({x, a, a, '*'});
            return true;
        }
        return join(x, 0, n, [&](int, int j, Step e) {
            amend(sub, j);
            sub.push_back(e);
            return true;
        });
    }
    bool three(I x, Graph& sub) const {
        if (two(x, sub)) return true;
        if (join(x, n, d.size(), [&](int i, int j, Step e) {
            amend(sub, i);
            if (i != j) amend(sub, j);
            sub.push_back(e);
            return true;
        })) return true;
        for (int i = 0; i < n; ++i) {
            if (inverse(x, d[i].v, [&](I y, Step e) {
                if (!two(y, sub)) return false;
                sub.push_back(e);
                return true;
            })) return true;
        }
        return false;
    }
};
} // namespace joint
