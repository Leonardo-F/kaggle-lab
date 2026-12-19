"""Full V5 Invsqrt circuit: centred signed-digit quadratic Horner + deferred adders.

This is the first legal (non-coarse-only) V5 Invsqrt prototype.  It extends the
parity-normalised 256-entry quadratic model of :mod:`v5.invsqrt.model` with a
cheap reversible delta block.

Numerics
--------
Normalise ``x`` to ``y = x << z`` (``y`` in ``[2**21, 2**22)``); the table
address is ``(parity << 7) | ((y >> 14) & 127)`` and the 14-bit remainder is
``r = y & 0x3fff``.  For each address and ``r in [0, 2**14)`` fit, in the
centred coordinate ``u = (2*r - 16383) / 2**22``,

    y_target = 2**10 * 2**(parity/2) / sqrt((2**21 + mant*2**14) + r)  (~ 0.5..1)

by a quadratic and store positive integer coefficients ``C0, C1, C2`` with
``(F0, F1, F2) = (30, 20, 10)``.  Let ``e_i = 2*r_i - 1``.  Then

    V1 = C1 - sum_i e_i * shift(C2, i + F1 - F2 - 21 - 1)
    V0 = C0 - sum_i e_i * shift(V1, i + F0 - F1 - 21 - 1)
    phase = (V0 << (z // 2)) / 2**40   (turns)

gives a max |phase error| / tolerance of 0.784 over all 3,133,452 legal x
(after a two-iteration per-segment recentring of C0).  The table has 256
entries; ``C1``/``C2`` fit in 19/9 bits, so the loaded state is only 58 bits.

Delta block
-----------
The old V2.10 route applied the linear and quadratic corrections through
separate long products and paid for each row twice.  Here:

* the 14 signed-digit rows are pm1 rows (``e_i = 2*r_i - 1``): each row only
  complements its target window with one CNOT, adds a truncated shifted
  coefficient, and complements back.  There is no operand register and no
  Booth selection network;
* row windows are trimmed to the highest bit any reachable input can change
  (computed once from the bit-exact integer model), so a row costs only
  ``window_length - 1`` Toffolis;
* forward rows use the measurement-based deferred-phase adder pair
  (``_fd_add`` / ``_md_add``): only two carry wires are alive during the
  forward add, and the inverse recomputes the carries, pays the pending phase
  debts with conditional Zs and splits the carry chain when a window is long.
  This cuts the carry-qubit peak from 27 to about half of the window.

The table is one 256-entry unary-iteration lookup.  A windowed four-level
shift applies the phase word (30 bits + 10 headroom = 40 bits) without
rotating all 40 qubits at every level.

The deferred-phase adder structure follows the standard measurement-based
carry technique described in public QCC notes (measure each carry in the X
basis, keep the outcome bit, and pay the phase debt in the inverse add); the
implementation here is a compact re-derivation written for V5.
"""

from __future__ import annotations

from fractions import Fraction

import kickmix as km
import numpy as np

from v5.invsqrt import model
from v5.invsqrt.circuit import FLAGS, PHASE_BITS, WIDTH


# Fitted fixed-point shapes.  F0 is the number of fractional bits of the
# unshifted phase word; V0 ends up approximately 2**30 * 1/sqrt(x_shifted).
F0, F1, F2 = 30, 20, 10
FRAC = model.TOP  # 21 fractional bits in the normalised mantissa
A_BITS = model.MANTISSA_BITS  # 7 segment bits
R_BITS = model.RESIDUAL_BITS  # 14 remainder bits
PAIRS = 1 << (A_BITS + 1)  # 256
MAX_PAIRS = 10
HEADROOM = PHASE_BITS - F0  # 10
_ROW_SCALE = 16383.0 / 2.0**22


def _fit_tables():
    """Fit centred quadratic coefficients for 1/sqrt(m) and recentre C0.

    The fit is in the centred coordinate u = (2r-16383)/2**22 (so the
    signed-digit Horner variable is exactly sum_i e_i 2^i / 2**22).  One
    recentring pass on C0 removes the systematic absolute offset of the
    rounded Chebyshev fit and lowers the worst error from 1.04 to 0.784
    tolerance for the (30,20,10) shape.
    """
    seg = np.arange(PAIRS, dtype=np.int64)
    parity = seg >> A_BITS
    mant = seg & ((1 << A_BITS) - 1)
    lo = (1 << FRAC) + (mant << R_BITS)
    r = np.arange(1 << R_BITS, dtype=np.int64)

    target = (2.0**10) * (2.0 ** (parity[:, None] / 2.0)) / np.sqrt(
        lo[:, None].astype(np.float64) + r[None, :])

    s = (2 * r - 16383) / 16383.0
    vand = np.vstack([np.ones_like(s), s, s * s]).T
    cs = np.linalg.lstsq(vand, target.T, rcond=None)[0].T
    c0 = cs[:, 0]
    c1 = -cs[:, 1] / _ROW_SCALE
    c2 = cs[:, 2] / _ROW_SCALE**2

    c0i = np.rint(c0 * 2.0**F0).astype(np.int64)
    c1i = np.rint(c1 * 2.0**F1).astype(np.int64)
    c2i = np.rint(c2 * 2.0**F2).astype(np.int64)

    e = 2 * ((r[None, :] >> np.arange(R_BITS)[:, None]) & 1) - 1

    def evaluate(c0v, c1v, c2v):
        v = np.broadcast_to(c1v[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
        for i, sh in enumerate(i + F1 - F2 - FRAC - 1 for i in range(R_BITS)):
            src = (c2v[:, None] >> (-sh)) if sh < 0 else (c2v[:, None] << sh)
            v = v - e[i][None, :] * src
        v1 = v
        v0 = np.broadcast_to(c0v[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
        for i, sh in enumerate(i + F0 - F1 - FRAC - 1 for i in range(R_BITS)):
            src = (v1 >> (-sh)) if sh < 0 else (v1 << sh)
            v0 = v0 - e[i][None, :] * src
        return v0

    for _ in range(3):
        v0 = evaluate(c0i, c1i, c2i)
        err = v0 - target * 2.0**F0
        mid = 0.5 * (err.max(axis=1) + err.min(axis=1))
        c0i = c0i - np.rint(mid).astype(np.int64)

    return c0i, c1i, c2i, r


C0, C1, C2, _R = _fit_tables()
W1 = int(C1.max()).bit_length()
W2 = int(C2.max()).bit_length()
assert W1 <= F1 and W2 <= F2 and int(C0.max()).bit_length() <= F0
MAIN_BITS = F0 + W1 + W2


def _row_plan():
    """Exhaustive row windows: (remainder bit, shift, changed-bit bound).

    A row only needs to touch target bits ``max(0, shift) .. top-1`` where
    ``top`` is the highest bit that the row can ever change for any reachable
    normalised input.  The bound is computed with the exact integer Horner
    recursion used by the circuit.
    """
    e = 2 * ((_R[None, :] >> np.arange(R_BITS)[:, None]) & 1) - 1
    plan = []
    # Step j=1: V1 = C1 - sum_i e_i * shift(C2, i + F1 - F2 - FRAC - 1)
    shifts1 = [i + F1 - F2 - FRAC - 1 for i in range(R_BITS)]
    v1 = np.broadcast_to(C1[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
    p1 = []
    for i, sh in enumerate(shifts1):
        src = (C2[:, None] >> (-sh)) if sh < 0 else (C2[:, None] << sh)
        before = v1.copy()
        v1 = v1 - e[i][None, :] * src
        diff = before ^ v1
        top = int(int(diff.max()).bit_length()) if np.any(diff) else 0
        p1.append((i, sh, top))
    plan.append(p1)
    # Step j=0: V0 = C0 - sum_i e_i * shift(V1, i + F0 - F1 - FRAC - 1)
    shifts0 = [i + F0 - F1 - FRAC - 1 for i in range(R_BITS)]
    v0 = np.broadcast_to(C0[:, None], (PAIRS, 1 << R_BITS)).astype(np.int64).copy()
    p0 = []
    for i, sh in enumerate(shifts0):
        src = (v1 >> (-sh)) if sh < 0 else (v1 << sh)
        before = v0.copy()
        v0 = v0 - e[i][None, :] * src
        diff = before ^ v0
        top = int(int(diff.max()).bit_length()) if np.any(diff) else 0
        p0.append((i, sh, top))
    plan.append(p0)
    return plan


PLANS = _row_plan()


# ---------------------------------------------------------------------------
# Basic reversible primitives


def _swaps(b: km.CircuitBuilder, ctl, reg, m: int, width: int, inverse: bool) -> None:
    """Move ``reg[0:width]`` up by ``m`` (or back), one CSWAP per bit."""
    idx = range(width - 1, -1, -1) if not inverse else range(width)
    for i in idx:
        b.cswap(ctl, reg[i], reg[i + m])


def _phase_if_all_one(b: km.CircuitBuilder, qs) -> None:
    """Z on the all-ones subspace of a short register, measured back to clean."""
    n = len(qs)
    if n == 1:
        b.z(qs[0])
    elif n == 2:
        b.cz(qs[0], qs[1])
    elif n == 3:
        b.ccz(qs[0], qs[1], qs[2])
    else:
        acc = b.alloc_qubits(n - 3)
        b.init_and(qs[0], qs[1], acc[0])
        for i in range(1, n - 3):
            b.init_and(acc[i - 1], qs[i + 1], acc[i])
        b.ccz(acc[n - 4], qs[n - 2], qs[n - 1])
        for i in range(n - 4, 0, -1):
            b.del_and(acc[i - 1], qs[i + 1], acc[i])
        b.del_and(qs[0], qs[1], acc[0])
        b.free(acc)


def _normalise(b: km.CircuitBuilder, x, flags, inverse: bool = False) -> None:
    """Normalise x in place: flags = (parity, bits of z//2) with z leading zeros.

    Forward uses a multi-controlled X for each zero test and moves only the
    non-wrapping part of x.  The inverse measures each flag with HMR and pays
    the phase kickback by a conditional all-ones phase over the top bits.
    """
    order = range(FLAGS) if inverse else range(FLAGS - 1, -1, -1)
    for j in order:
        m = 1 << j
        top = x[WIDTH - m:]
        if not inverse:
            b.x(top)
            b.multi_controlled_x(top, flags[j])
            b.x(top)
        _swaps(b, flags[j], x, m, WIDTH - m, inverse)
        if inverse:
            bit = b.alloc_bits(1)
            b.hmr(km.array([flags[j]]), bit)
            b.push_condition(bit[0])
            b.x(top)
            _phase_if_all_one(b, top)
            b.x(top)
            b.pop_condition()
            b.free(bit)


# ---------------------------------------------------------------------------
# Deferred-phase adder pair (measure carries forward; pay phase debt in reverse)


def _fd_add(b, a, t, cin=None):
    """``t += a + cin`` mod 2**len(t), cost len(t)-1 Toffoli, 2 carry qubits.

    Returns one classical bit per internal carry.  The forward measurement
    outcomes are kept; the inverse pass uses them to cancel the HMR phases.
    """
    m = len(t)
    a = list(a)[:m]
    t = list(t)
    w = len(a)
    bits = []
    pool = b.alloc_qubits(2) if m > 2 else km.array([])
    ci = cin
    owned = False

    def measure(q):
        bit = b.alloc_bits(1)
        b.hmr(km.array([q]), bit)
        bits.append(bit[0])

    for i in range(m - 2):
        new = pool[i % 2]
        if i < w:
            if ci is not None:
                b.cx(ci, a[i])
                b.cx(ci, t[i])
            b.init_and(a[i], t[i], new)
            if ci is not None:
                b.cx(ci, new)
                b.cx(ci, a[i])
            b.cx(a[i], t[i])
        else:
            assert ci is not None
            b.init_and(ci, t[i], new)
            b.cx(ci, t[i])
        if owned:
            measure(ci)
        ci = new
        owned = True
    j, top = m - 2, m - 1
    if top < w:
        b.cx(a[top], t[top])
    if j < w:
        if ci is not None:
            b.cx(ci, a[j])
            b.cx(ci, t[j])
        b.ccx(a[j], t[j], t[top])
        if ci is not None:
            b.cx(ci, t[top])
            b.cx(ci, t[j])
            b.cx(ci, a[j])
        b.cx(a[j], t[j])
    else:
        assert ci is not None
        b.ccx(ci, t[j], t[top])
    if ci is not None:
        b.cx(ci, t[j])
    if owned:
        measure(ci)
    if m > 2:
        b.free(pool)
    return bits


def _md_add(b, a, t, ms, cin=None, split=None):
    """Exact inverse of ``_fd_add``, paying the pending measurement phase debts.

    With ``split`` set, the carry chain is cut in two and at most roughly half
    of the carries are alive at once; the low chain is recomputed only inside
    a measurement-conditioned block.
    """
    m = len(t)
    a = list(a)[:m]
    t = list(t)
    w = len(a)
    n_c = max(0, m - 2)
    assert len(ms) == n_c
    s = split if split is not None and 1 <= split <= n_c else n_c
    b.x(km.array(t))
    low = b.alloc_qubits(s) if s else km.array([])
    high = []

    def car(j):
        return low[j - 1] if j <= s else high[j - s - 1]

    def carry_in(i):
        return car(i) if i else cin

    def up(i):
        ci = carry_in(i)
        c = car(i + 1)
        if i < w:
            if ci is not None:
                b.cx(ci, a[i])
                b.cx(ci, t[i])
            b.init_and(a[i], t[i], c)
            if ci is not None:
                b.cx(ci, c)
        else:
            assert ci is not None
            b.init_and(ci, t[i], c)
        b.push_condition(ms[i])
        b.z(c)
        b.pop_condition()

    def down(i):
        ci = carry_in(i)
        c = car(i + 1)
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

    for i in range(s):
        up(i)
    if s < n_c:
        ci = carry_in(s - 1)
        if s - 1 < w:
            if ci is not None:
                b.cx(ci, a[s - 1])
            b.cx(a[s - 1], t[s - 1])
        else:
            assert ci is not None
            b.cx(ci, t[s - 1])
        for i in range(s - 2, -1, -1):
            down(i)
        if s > 1:
            b.free(km.array(list(low)[:s - 1]))
        high.extend(b.alloc_qubits(n_c - s))
        for i in range(s, n_c):
            up(i)
    j, top = m - 2, m - 1
    ci = carry_in(j) if n_c else cin
    if top < w:
        b.cx(a[top], t[top])
    if j < w:
        if ci is not None:
            b.cx(ci, a[j])
            b.cx(ci, t[j])
        b.ccx(a[j], t[j], t[top])
        if ci is not None:
            b.cx(ci, t[top])
            b.cx(ci, t[j])
            b.cx(ci, a[j])
        b.cx(a[j], t[j])
    else:
        assert ci is not None
        b.ccx(ci, t[j], t[top])
    if ci is not None:
        b.cx(ci, t[j])
    if s < n_c:
        for i in range(n_c - 1, s - 1, -1):
            down(i)
        b.free(km.array(high))
        bit = b.alloc_bits(1)
        b.hmr(km.array([low[s - 1]]), bit)
        b.free(km.array([low[s - 1]]))
        b.push_condition(bit[0])
        rep = b.alloc_qubits(s)
        for i in range(s):
            ci = cin if i == 0 else rep[i - 1]
            if i < w:
                b.cx(a[i], t[i])
                if ci is not None:
                    b.cx(ci, a[i])
                b.init_and(a[i], t[i], rep[i])
                if ci is not None:
                    b.cx(ci, rep[i])
            else:
                assert ci is not None
                b.cx(ci, t[i])
                b.init_and(ci, t[i], rep[i])
        b.z(rep[s - 1])
        for i in range(s - 1, -1, -1):
            ci = cin if i == 0 else rep[i - 1]
            if i < w:
                if ci is not None:
                    b.cx(ci, rep[i])
                b.del_and(a[i], t[i], rep[i])
                if ci is not None:
                    b.cx(ci, a[i])
                b.cx(a[i], t[i])
            else:
                assert ci is not None
                b.del_and(ci, t[i], rep[i])
                b.cx(ci, t[i])
        b.free(rep)
        b.pop_condition()
    else:
        for i in range(n_c - 1, -1, -1):
            down(i)
        b.free(low)
    b.x(km.array(t))


# ---------------------------------------------------------------------------
# Horner row and phase blocks


def _signed_row_step(b, x, src, tgt, plan, j: int, *, inverse: bool, store: dict) -> None:
    """Apply ``tgt -= sum_i e_i shift(src, ...)`` with pm1 rows.

    Forward rows use the deferred-phase adder pair.  For a row with suffix
    shift ``sh`` the target window is ``tgt[max(0, sh):top]``; complementing
    that window with a CNOT turns ``+op`` into ``-op`` when ``x[i] = 1``,
    exactly implementing ``-e_i = -(2x[i]-1)``.
    """
    seq = list(reversed(plan)) if inverse else plan
    for i, sh, top in seq:
        start = max(0, sh)
        if top <= start:
            continue
        win = tgt[start:top]
        op = src[-sh:] if sh < 0 else src
        b.cx(x[i], win)
        if not inverse:
            store[(j, i)] = _fd_add(b, op, win)
        else:
            n_c = max(0, len(win) - 2)
            _md_add(b, op, win, store.pop((j, i)),
                    split=((n_c + 1) // 2 if n_c > 1 else None))
        b.cx(x[i], win)


def _phase_word(b, word, shift_flags) -> None:
    """Windowed shift of the 40-bit phase frame by the four k bits, then Z_POW."""
    wy = F0
    windows = [wy, wy + 1, wy + 3, wy + 2]
    for j in range(4):
        _swaps(b, shift_flags[j], word, 1 << j, windows[j], False)
    for i in range(wy + MAX_PAIRS):
        # Z_POW exponent is in half turns: 2**i / 2**(PHASE_BITS-1).
        b.z_pow(word[i], Fraction(1 << i, 1 << (PHASE_BITS - 1)))
    for j in reversed(range(4)):
        _swaps(b, shift_flags[j], word, 1 << j, windows[j], True)


def build_full() -> km.Circuit:
    """Build the full legal V5 Invsqrt phase oracle."""
    b = km.CircuitBuilder()
    x = b.create_quantum_register(WIDTH, 'x')
    flags = b.alloc_qubits(FLAGS)
    _normalise(b, x, flags)

    addr = km.array(list(x[model.RESIDUAL_BITS:model.TOP]) + [flags[0]])
    words = [int(C0[a]) | (int(C1[a]) << F0) | (int(C2[a]) << (F0 + W1))
             for a in range(PAIRS)]
    main = b.alloc_qubits(MAIN_BITS)
    b.init_lookup(table=words, address=addr, target=main)

    v0 = main[:F0]
    v1 = main[F0:F0 + W1]
    v2 = main[F0 + W1:]

    store: dict = {}
    _signed_row_step(b, x, v2, v1, PLANS[0], 0, inverse=False, store=store)
    _signed_row_step(b, x, v1, v0, PLANS[1], 1, inverse=False, store=store)

    extra = b.alloc_qubits(HEADROOM)
    scaled = v0 + extra
    _phase_word(b, scaled, flags[1:])
    b.free(extra)

    _signed_row_step(b, x, v1, v0, PLANS[1], 1, inverse=True, store=store)
    _signed_row_step(b, x, v2, v1, PLANS[0], 0, inverse=True, store=store)

    b.del_lookup(table=words, address=addr, target=main)
    b.free(main)
    _normalise(b, x, flags, inverse=True)
    b.free(flags)
    return b.finish_circuit()


__all__ = ['build_full', 'build']

# Friendly alias for callers that just import a build function.
build = build_full
