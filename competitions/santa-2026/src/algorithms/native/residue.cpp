// A bounded inverse search for one removed cone. Each retained value has
// price zero. Any result in the first arithmetic shell has price one.
// The two sides of a signed representation can independently use the shell.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <unordered_set>
#include <vector>
using namespace std;
using I = int64_t;
struct Edge { I v, a, b; char op; };
using Path = vector<Edge>;

class Search {
    I limit;
    int width, best;
    vector<I> base;
    vector<Edge> shell;
    vector<int> slots;
    vector<vector<pair<I,Path>>> layers;
    Path answer;
    // Negative IDs are retained values. Zero means absent.
    size_t locate(I v) const {
        uint64_t h = v * 0x9e3779b97f4a7c15ULL;
        size_t k = (h ^ (h >> 32)) & (slots.size()-1);
        while (int j = slots[k]) {
            if ((j < 0 ? base[-j-1] : shell[j-1].v) == v) break;
            k = (k+1) & (slots.size()-1);
        }
        return k;
    }
    int find(I v) const { return slots[locate(v)]; }
    void add(I v, I x, I y, char op) {
        int& j = slots[locate(v)];
        if (j) return;
        shell.push_back({v, x, y, op});
        j = int(shell.size());
    }
    // Paths run backwards. Collapse identical outputs at the terminal join.
    // Reject a proposed recipe if an operand would depend on a later write.
    void finish(const Path& path) {
        unordered_set<I> made;
        Path forward;
        for (auto it = path.rbegin(); it != path.rend(); ++it) {
            auto available = [&](I x) { return find(x) < 0 || made.count(x); };
            if (available(it->v)) continue;
            if (!available(it->a) || !available(it->b)) return;
            made.insert(it->v);
            forward.push_back(*it);
        }
        if (int(forward.size()) < best) {
            best = int(forward.size());
            answer = move(forward);
        }
    }
    void offer(I q, Path& path) {
        int d = int(path.size());
        if (d >= best) return;
        int j = find(q);
        if (j < 0) return finish(path);
        if (d+1 >= best) return;
        if (j) {
            path.push_back(shell[j-1]);
            finish(path);
            path.pop_back();
        } else if (d+2 < best) {
            layers[d].emplace_back(q, path);
        }
    }
    void expand(I v, Path& path, int depth) {
        // A single inverse operation plus an optional shell lookup.
        for (I k : base) {
            auto direct = [&](I q, char op, bool reverse = false) {
                if (!q || q == v || (q >= v && !find(q))) return;
                path.push_back({v, reverse ? k : q, reverse ? q : k, op});
                offer(q, path);
                path.pop_back();
            };
            if (v > k) direct(v-k, '+');
            if (k > v) direct(k-v, '-', true);
            if (v <= limit-k && find(v+k)) direct(v+k, '-');
            if (k > 1 && v%k == 0) direct(v/k, '*');
            if (k > v && k%v == 0) direct(k/v, '/', true);
            if (k > 1 && (__int128)v*k <= limit && find(v*k)) direct(v*k, '/');
        }
        if (depth+2 >= best) return;
        // Also allow a paid multiplier m. At deeper levels use only retained
        // multipliers. The remainder can still be any cost-one expression.
        auto split = [&](I m, int id) {
            int price = 1 + (id > 0);
            if (m < 2 || m >= v || depth+price >= best) return;
            I q = v/m, r = v%m;
            auto trial = [&](I u, I rem, char op) {
                int k = rem ? find(rem) : -1;
                if (!k || depth+price+(rem != 0)+(k > 0 && k != id) >= best) return;
                I z = m*u;
                if (rem) {
                    path.push_back({v, z, rem, op});
                    if (k > 0 && k != id) path.push_back(shell[k-1]);
                }
                path.push_back({z, u, m, '*'});
                if (id) path.push_back(shell[id-1]);
                offer(u, path);
                path.resize(depth);
            };
            trial(q, r, '+');
            if (r && v <= limit-(m-r)) trial(q+1, m-r, '-');
        };
        for (I m : base) split(m, 0);
        if (depth == 0)
            for (size_t i = 0; i < shell.size(); ++i) split(shell[i].v, int(i)+1);

        // One join of two shell values, including non-normalized offsets.
        if (depth+3 >= best || depth > 1) return;
        for (auto e : shell) {
            I x = e.v;
            auto join = [&](I y, char op, bool rev = false) {
                int j = find(y);
                if (!j) return;
                path.push_back({v, rev ? y : x, rev ? x : y, op});
                path.push_back(e);
                offer(y, path);
                path.resize(depth);
            };
            if (x < v) join(v-x, '+');
            if (x > v) join(x-v, '-');
            if (x <= limit-v) join(x+v, '-', true);
            if (x > 1 && v%x == 0) join(v/x, '*');
            if (x > v && x%v == 0) join(x/v, '/');
            if (depth+3 >= best) break;
        }
    }
public:
    Search(I cap, vector<I> anchors, int budget, int w)
        : limit(cap), width(w), best(budget+1), base(move(anchors)), layers(budget+1) {
        size_t n = base.size(), capacity = 16;
        while (capacity < 3*n*(n+1)) capacity *= 2;
        slots.resize(capacity);
        sort(base.begin(), base.end());
        for (int i = 0; i < int(n); ++i) slots[locate(base[i])] = -i-1;
        for (I x : base) for (I y : base) {
            if (y > x) break;
            if (x <= limit-y) add(x+y, x, y, '+');
            if (x > y) add(x-y, x, y, '-');
            if ((__int128)x*y <= limit) add(x*y, x, y, '*');
            if (x%y == 0) add(x/y, x, y, '/');
        }
    }
    Path run(I goal) {
        Path path;
        offer(goal, path);
        for (int d = 0; d+2 < best; ++d) {
            auto& layer = layers[d];
            stable_sort(layer.begin(), layer.end(), [](auto& a, auto& b) {
                return a.first < b.first;
            });
            I prev = 0;
            int left = width;
            for (auto& [v,p] : layer) {
                if (v == prev) continue;
                if (!left-- || d+2 >= best) break;
                prev = v;
                expand(v,p,d);
            }
            layer.clear();
        }
        return answer;
    }
};

int main(int argc, char** argv) try {
    I limit, goal;
    int n, nt;
    if (argc != 3 || !(cin >> limit >> n >> nt) || n < 1 || n > 512 || nt != 1 ||
        limit < 1 || limit > 1'000'000'000'000'000'000LL) return 2;
    vector<I> pool(n);
    for (I& x : pool) if (!(cin >> x) || x <= 0 || x > limit) return 2;
    int budget = stoi(argv[1]), width = stoi(argv[2]);
    if (!(cin >> goal) || goal < 1 || goal > limit || budget < 1 ||
        budget > 16 || width < 1 || width > 128) return 2;
    auto path = Search(limit, move(pool), budget, width).run(goal);
    cout << path.size() << '\n';
    for (auto e : path) cout << e.v << ' ' << e.op << ' ' << e.a << ' ' << e.b << '\n';
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 2;
}
