"""V5 Invsqrt v5 builder: 3-block carry split, Q 91 -> 89 (score 163,944.80).

`circuit_v5.py` extends `circuit_v4.py` with a 3-block deferred adder
(`_md_add3`) and per-window split tuning:

* windows of length 27 use a 3-block split (9, 16) (extra carry peak 11);
* windows of length 23 use a 3-block split (9, 12);
* windows of 14..21 use a 2-block split `L-12`, also peak 11;
* windows <=13 keep the plain ripple adder.

The Horner peak is therefore 78 + 11 = 89, exactly the phase-frame peak, so
Q reaches 89 (from 91).  Mean Toffoli rises from 1571.0 to 1594.0; the score
improves from 165,536.71 to 163,944.80 (official 1-shot PASS).
Everything numeric (rounded F=(28,19,8), parity in x[21], dropped constant top
bit, 35 rotations, error 0.9175) is unchanged from v4.
"""
from __future__ import annotations
import os
from fractions import Fraction
import numpy as np
import kickmix as km
from v5.invsqrt import model
from v5.invsqrt.circuit import FLAGS, PHASE_BITS, WIDTH
from v5.invsqrt.circuit_full import _swaps, _phase_if_all_one, _normalise, _fd_add, _md_add

F0, F1, F2 = map(int, os.environ.get('QCC_F', '28,19,8').split(','))
FRAC = model.TOP; A_BITS = model.MANTISSA_BITS; R_BITS = model.RESIDUAL_BITS
PAIRS = 1 << (A_BITS + 1); MAX_PAIRS = 10
FRAME = F0 + MAX_PAIRS
_RSCALE = 16383.0 / 2.0**22
RND = True


def _shift_rnd(v, sh):
    if sh >= 0:
        return v << sh
    return (v >> (-sh)) + ((v >> (-sh - 1)) & 1)


def _fit_tables():
    seg = np.arange(PAIRS, dtype=np.int64)
    parity = seg >> A_BITS; mant = seg & ((1 << A_BITS) - 1)
    lo = (1 << FRAC) + (mant << R_BITS); r = np.arange(1 << R_BITS, dtype=np.int64)
    target = (2.0**10) * (2.0 ** (parity[:, None] / 2.0)) / np.sqrt(
        lo[:, None].astype(np.float64) + r[None, :])
    sv = (2 * r - 16383) / 16383.0
    V = np.vstack([np.ones_like(sv), sv, sv * sv]).T
    cs = np.linalg.lstsq(V, target.T, rcond=None)[0].T
    c0 = cs[:, 0]; c1 = -cs[:, 1] / _RSCALE; c2 = cs[:, 2] / _RSCALE**2
    C0 = np.rint(c0 * 2.0**F0).astype(np.int64)
    C1 = np.rint(c1 * 2.0**F1).astype(np.int64)
    C2 = np.rint(c2 * 2.0**F2).astype(np.int64)
    e = 2 * ((r[None, :] >> np.arange(R_BITS)[:, None]) & 1) - 1

    def evaluate(c0v, c1v, c2v):
        v = np.broadcast_to(c1v[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
        for i, sh in enumerate(i + F1 - F2 - FRAC - 1 for i in range(R_BITS)):
            v = v - e[i][None, :] * _shift_rnd(c2v[:, None], sh)
        v1 = v
        vv = np.broadcast_to(c0v[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
        for i, sh in enumerate(i + F0 - F1 - FRAC - 1 for i in range(R_BITS)):
            vv = vv - e[i][None, :] * _shift_rnd(v1, sh)
        return vv

    for _ in range(3):
        v0 = evaluate(C0, C1, C2)
        err = v0 - target * 2.0**F0
        C0 = C0 - np.rint(0.5 * (err.max(axis=1) + err.min(axis=1))).astype(np.int64)
    return C0, C1, C2, r


C0, C1, C2, _R = _fit_tables()
W1 = int(C1.max()).bit_length(); W2 = int(C2.max()).bit_length()
assert W1 <= F1 and W2 <= F2 and int(C0.max()).bit_length() <= F0
MAIN_BITS = F0 + W1 + W2


def _row_plan():
    e = 2 * ((_R[None, :] >> np.arange(R_BITS)[:, None]) & 1) - 1
    shifts1 = [i + F1 - F2 - FRAC - 1 for i in range(R_BITS)]
    v1 = np.broadcast_to(C1[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
    p1 = []
    for i, sh in enumerate(shifts1):
        before = v1.copy(); v1 = v1 - e[i][None, :] * _shift_rnd(C2[:, None], sh)
        diff = before ^ v1; top = int(int(diff.max()).bit_length()) if np.any(diff) else 0
        p1.append((i, sh, top))
    shifts0 = [i + F0 - F1 - FRAC - 1 for i in range(R_BITS)]
    v0 = np.broadcast_to(C0[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
    p0 = []
    for i, sh in enumerate(shifts0):
        before = v0.copy(); v0 = v0 - e[i][None, :] * _shift_rnd(v1, sh)
        diff = before ^ v0; top = int(int(diff.max()).bit_length()) if np.any(diff) else 0
        p0.append((i, sh, top))
    return [p1, p0]


PLANS = _row_plan()


def _row(b, x, src, tgt, plan, j, inverse, store):
    seq = list(reversed(plan)) if inverse else plan
    for i, sh, top in seq:
        start = max(0, sh)
        if top <= start:
            continue
        win = tgt[start:top]
        if sh < 0:
            op = src[-sh:]
            cin = src[-sh - 1] if -sh - 1 < len(src) else None
        else:
            op = src
            cin = None
        b.cx(x[i], win)
        if not inverse:
            store[(j, i)] = _fd_add(b, op, win, cin)
        else:
            n_c = max(0, len(win) - 2)
            ms = store.pop((j, i))
            if L == 27:
                _md_add3(b, op, win, ms, cin, 9, 16)
            elif L == 25:
                _md_add3(b, op, win, ms, cin, 9, 14)
            elif L == 23:
                _md_add3(b, op, win, ms, cin, 9, 12)
            else:
                _md_add(b, op, win, ms, cin,
                        split=(max(1, L - 12) if n_c > 1 else None))
        b.cx(x[i], win)


def _phase(b, word, shift_flags):
    wy = F0
    windows = [wy, wy + 1, wy + 3, wy + 2]
    for j in range(4):
        _swaps(b, shift_flags[j], word, 1 << j, windows[j], False)
    # word bit at shifted position pos has weight 2**(pos + (30-F0)) in q units.
    extra_shift = 30 - F0
    for pos in range(len(word)):
        b.z_pow(word[pos], Fraction(1 << (pos + extra_shift), 1 << (PHASE_BITS - 1)))
    for j in reversed(range(4)):
        _swaps(b, shift_flags[j], word, 1 << j, windows[j], True)




# --- v3 tweaks over candidate2 -------------------------------------------------
TOP_CONST = 1 << 27
C0S = C0 - TOP_CONST
W0 = 27
MAIN_BITS = W0 + W1 + W2
# Reordered first Horner step: same multiset, lower trimmed cost (118 vs 120 per
# direction, max window length 16).  Inverse applies this list reversed.
PLANS[0] = [
    (9, -2, 14), (7, -4, 11), (8, -3, 12), (4, -7, 7), (11, 0, 14),
    (1, -10, 0), (5, -6, 12), (10, -1, 14), (2, -9, 0), (6, -5, 14),
    (12, 1, 15), (3, -8, 0), (0, -11, 0), (13, 2, 18),
]


def _ripple_add(b, a, t, subtract=False, cin=None):
    a = list(a); t = list(t); m = len(t); a = a[:m]; w = len(a)
    if subtract:
        b.x(km.array(t))
    c = b.alloc_qubits(max(0, m - 2)) if m >= 2 else km.array([])
    def carry_in(i):
        return c[i - 1] if i > 0 else cin
    for i in range(m - 2):
        ci = carry_in(i)
        if i < w:
            if ci is not None:
                b.cx(ci, a[i]); b.cx(ci, t[i])
            b.init_and(a[i], t[i], c[i])
            if ci is not None:
                b.cx(ci, c[i])
        else:
            assert ci is not None
            b.init_and(ci, t[i], c[i])
    j, top = m - 2, m - 1
    ci = carry_in(j)
    if top < w:
        b.cx(a[top], t[top])
    if j < w:
        if ci is not None:
            b.cx(ci, a[j]); b.cx(ci, t[j])
        b.ccx(a[j], t[j], t[top])
        if ci is not None:
            b.cx(ci, t[top]); b.cx(ci, t[j]); b.cx(ci, a[j])
        b.cx(a[j], t[j])
    else:
        assert ci is not None
        b.ccx(ci, t[j], t[top])
    if ci is not None:
        b.cx(ci, t[j])
    for i in range(m - 3, -1, -1):
        ci = carry_in(i)
        if i < w:
            if ci is not None:
                b.cx(ci, c[i])
            b.del_and(a[i], t[i], c[i])
            if ci is not None:
                b.cx(ci, a[i])
            b.cx(a[i], t[i])
        else:
            assert ci is not None
            b.del_and(ci, t[i], c[i])
            b.cx(ci, t[i])
    if len(c):
        b.free(c)
    if subtract:
        b.x(km.array(t))


def _md_add3(b, a, t, ms, cin, s1, s2):
    """Inverse of fd_add with a carry chain split into 3 blocks at 0<s1<s2<n_c."""
    m = len(t); a = list(a)[:m]; t = list(t); w = len(a); n_c = m - 2
    assert len(ms) == n_c and 0 < s1 < s2 < n_c
    b.x(km.array(t))
    carries = {}
    def carry_in(i):
        return cin if i == 0 else carries[i]
    def up(i):
        ci = carry_in(i); c = carries[i + 1]
        if i < w:
            if ci is not None:
                b.cx(ci, a[i]); b.cx(ci, t[i])
            b.init_and(a[i], t[i], c)
            if ci is not None:
                b.cx(ci, c)
        else:
            assert ci is not None
            b.init_and(ci, t[i], c)
        b.push_condition(ms[i]); b.z(c); b.pop_condition()
    def down(i):
        ci = carry_in(i); c = carries[i + 1]
        if i < w:
            if ci is not None:
                b.cx(ci, c)
            b.del_and(a[i], t[i], c)
            if ci is not None:
                b.cx(ci, a[i])
            b.cx(a[i], t[i])
        else:
            assert ci is not None
            b.del_and(ci, t[i], c)
            b.cx(ci, t[i])
    # ---- block 1: c1..c_s1 ----
    blk1 = b.alloc_qubits(s1)
    for j in range(1, s1 + 1):
        carries[j] = blk1[j - 1]
    for i in range(0, s1):
        up(i)
    ci = carry_in(s1 - 1)
    if s1 - 1 < w:
        if ci is not None:
            b.cx(ci, a[s1 - 1])
        b.cx(a[s1 - 1], t[s1 - 1])
    else:
        assert ci is not None
        b.cx(ci, t[s1 - 1])
    for i in range(s1 - 2, -1, -1):
        down(i)
    if s1 > 1:
        b.free(km.array(list(blk1)[:s1 - 1]))
    for j in range(1, s1):
        del carries[j]
    # ---- block 2: c_{s1+1}..c_s2 ----
    blk2 = b.alloc_qubits(s2 - s1)
    for j in range(s1 + 1, s2 + 1):
        carries[j] = blk2[j - s1 - 1]
    for i in range(s1, s2):
        up(i)
    ci = carry_in(s2 - 1)
    if s2 - 1 < w:
        if ci is not None:
            b.cx(ci, a[s2 - 1])
        b.cx(a[s2 - 1], t[s2 - 1])
    else:
        assert ci is not None
        b.cx(ci, t[s2 - 1])
    for i in range(s2 - 2, s1 - 1, -1):
        down(i)
    if s2 - s1 > 1:
        b.free(km.array(list(blk2)[:s2 - s1 - 1]))
    for j in range(s1 + 1, s2):
        del carries[j]
    # ---- block 3: c_{s2+1}..c_nc ----
    blk3 = b.alloc_qubits(n_c - s2)
    for j in range(s2 + 1, n_c + 1):
        carries[j] = blk3[j - s2 - 1]
    for i in range(s2, n_c):
        up(i)
    j, top = n_c, m - 1
    ci = carry_in(j)
    if top < w:
        b.cx(a[top], t[top])
    if j < w:
        if ci is not None:
            b.cx(ci, a[j]); b.cx(ci, t[j])
        b.ccx(a[j], t[j], t[top])
        if ci is not None:
            b.cx(ci, t[top]); b.cx(ci, t[j]); b.cx(ci, a[j])
        b.cx(a[j], t[j])
    else:
        assert ci is not None
        b.ccx(ci, t[j], t[top])
    if ci is not None:
        b.cx(ci, t[j])
    for i in range(n_c - 1, s2 - 1, -1):
        down(i)
    if len(blk3):
        b.free(blk3)
    for j in range(s2 + 1, n_c + 1):
        del carries[j]
    # ---- pay boundary debts (c_s2 then c_s1) ----
    def conditional_rep(start, end, ci0):
        s = end - start
        rep = b.alloc_qubits(s)
        for i in range(start, end):
            ci = ci0 if i == start else rep[i - start - 1]
            if i < w:
                b.cx(a[i], t[i])
                if ci is not None:
                    b.cx(ci, a[i])
                b.init_and(a[i], t[i], rep[i - start])
                if ci is not None:
                    b.cx(ci, rep[i - start])
            else:
                assert ci is not None
                b.cx(ci, t[i])
                b.init_and(ci, t[i], rep[i - start])
        b.z(rep[s - 1])
        for i in range(end - 1, start - 1, -1):
            ci = ci0 if i == start else rep[i - start - 1]
            if i < w:
                if ci is not None:
                    b.cx(ci, rep[i - start])
                b.del_and(a[i], t[i], rep[i - start])
                if ci is not None:
                    b.cx(ci, a[i])
                b.cx(a[i], t[i])
            else:
                assert ci is not None
                b.del_and(ci, t[i], rep[i - start])
                b.cx(ci, t[i])
        b.free(rep)
    bit2 = b.alloc_bits(1)
    b.hmr(km.array([carries[s2]]), bit2)
    b.free(km.array([carries[s2]]))
    b.push_condition(bit2[0])
    conditional_rep(s1, s2, carries[s1])
    b.pop_condition()
    bit1 = b.alloc_bits(1)
    b.hmr(km.array([carries[s1]]), bit1)
    b.free(km.array([carries[s1]]))
    b.push_condition(bit1[0])
    conditional_rep(0, s1, cin)
    b.pop_condition()
    b.x(km.array(t))


def _row4(b, x, src, tgt, plan, j, inverse, store):
    seq = list(reversed(plan)) if inverse else plan
    for i, sh, top in seq:
        start = max(0, sh)
        if top <= start:
            continue
        L = top - start
        win = tgt[start:top]
        if sh < 0:
            op = src[-sh:]
            cin = src[-sh - 1] if -sh - 1 < len(src) else None
        else:
            op = src; cin = None
        b.cx(x[i], win)
        if L <= 13:
            _ripple_add(b, op, win, subtract=inverse, cin=cin)
        elif not inverse:
            store[(j, i)] = _fd_add(b, op, win, cin)
        else:
            n_c = max(0, len(win) - 2)
            ms = store.pop((j, i))
            if L == 27:
                _md_add3(b, op, win, ms, cin, 9, 16)
            elif L == 25:
                _md_add3(b, op, win, ms, cin, 9, 14)
            elif L == 23:
                _md_add3(b, op, win, ms, cin, 9, 12)
            else:
                _md_add(b, op, win, ms, cin,
                        split=(max(1, L - 12) if n_c > 1 else None))
        b.cx(x[i], win)


def build_full():
    b = km.CircuitBuilder()
    x = b.create_quantum_register(WIDTH, 'x')
    flags = b.alloc_qubits(FLAGS)
    _normalise(b, x, flags)
    top = x[WIDTH - 1]; p = flags[0]
    b.x(top); b.cx(p, top); b.cx(top, p); b.free(km.array([p]))
    addr = km.array(x[model.RESIDUAL_BITS:WIDTH])
    words = [int(C0S[a]) | (int(C1[a]) << W0) | (int(C2[a]) << (W0 + W1)) for a in range(PAIRS)]
    main = b.alloc_qubits(MAIN_BITS)
    b.init_lookup(table=words, address=addr, target=main)
    v0 = main[:W0]; v1 = main[W0:W0 + W1]; v2 = main[W0 + W1:]
    store = {}
    _row4(b, x, v2, v1, PLANS[0], 0, False, store)
    _row4(b, x, v1, v0, PLANS[1], 1, False, store)
    topbit = b.alloc_qubits(1)[0]; b.x(topbit)
    head = b.alloc_qubits(MAX_PAIRS)
    scaled = v0 + km.array([topbit]) + head
    from fractions import Fraction
    wy = 28; windows = [wy, wy + 1, wy + 3, wy + 2]
    for j in range(4):
        _swaps(b, flags[1:][j], scaled, 1 << j, windows[j], False)
    for pos in range(len(scaled)):
        b.z_pow(scaled[pos], Fraction(1 << (pos + 2), 1 << (PHASE_BITS - 1)))
    for j in reversed(range(4)):
        _swaps(b, flags[1:][j], scaled, 1 << j, windows[j], True)
    b.free(head); b.x(topbit); b.free(km.array([topbit]))
    _row4(b, x, v1, v0, PLANS[1], 1, True, store)
    _row4(b, x, v2, v1, PLANS[0], 0, True, store)
    b.del_lookup(table=words, address=addr, target=main)
    b.free(main)
    par = b.alloc_qubits(1)[0]
    b.cx(top, par); b.x(top); b.cx(par, top)
    flags2 = km.array([par] + list(flags[1:]))
    _normalise(b, x, flags2, inverse=True)
    b.free(flags2)
    return b.finish_circuit()


if __name__ == '__main__':
    import time
    t=time.time(); c=build_full(); st=c.operation_statistics()
    print('Q',c.num_qubits,'static tof',st.num_toffoli_like,'rot',st.num_z_pow(min_clifford_hierarchy_level=4),'tlike',st.num_t_like,'build',round(time.time()-t,2))
