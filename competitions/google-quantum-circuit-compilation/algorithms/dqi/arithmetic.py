"""Reversible field arithmetic for the original DQI Pilot."""
from contextlib import contextmanager
from functools import cache

from .field import (
    BASIS4,
    BASIS12,
    COORDS4,
    DEGREE,
    ETA,
    K,
    PRODUCTS4,
    PRODUCTS12,
    TO_CUBIC,
    extension_mul,
    linear,
    mul,
    power,
)


class GateList:
    """CX and CCX instructions on integer-indexed wires."""

    def __init__(self):
        self.ops = []

    def cx(self, control, target):
        self.ops.append((control, target))

    def ccx(self, left, right, target):
        self.ops.append((left, right, target))

    def emit(self, builder, wires):
        for op in self.ops:
            emit = builder.cx if len(op) == 2 else builder.ccx
            emit(*(wires[i] for i in op))


@cache
def linear_ops(columns):
    """Synthesize an invertible binary matrix as an ordered CX network."""
    width = len(columns)
    rows = [sum(((word >> i) & 1) << j for j, word in enumerate(columns)) for i in range(width)]
    ops = []
    for i in range(width):
        pivot = next(j for j in range(i, width) if rows[j] >> i & 1)
        if i != pivot:
            rows[i], rows[pivot] = rows[pivot], rows[i]
            ops.extend(((i, pivot), (pivot, i), (i, pivot)))
        for j in range(width):
            if i != j and rows[j] >> i & 1:
                rows[j] ^= rows[i]
                ops.append((i, j))
    return tuple(reversed(ops))


def change_basis(builder, wires, columns, *, reverse=False):
    ops = linear_ops(tuple(columns))
    for control, target in reversed(ops) if reverse else ops:
        builder.cx(wires[control], wires[target])


def linear_xor(builder, source, target, columns):
    for control, word in zip(source, columns):
        for i, wire in enumerate(target):
            if word >> i & 1:
                builder.cx(control, wire)


def _selected(wires, mask):
    return [wire for i, wire in enumerate(wires) if mask >> i & 1]


def _xor_product(builder, left, right, target, terms):
    # Conjugate each CCX by parity and fanout changes of basis.
    for left_mask, right_mask, word in terms:
        a = _selected(left, left_mask)
        b = _selected(right, right_mask)
        out = _selected(target, word)
        if not out:
            continue
        for wire in a[1:]:
            builder.cx(wire, a[0])
        for wire in b[1:]:
            builder.cx(wire, b[0])
        for wire in out[1:]:
            builder.cx(out[0], wire)
        builder.ccx(a[0], b[0], out[0])
        for wire in reversed(out[1:]):
            builder.cx(out[0], wire)
        for wire in reversed(b[1:]):
            builder.cx(wire, b[0])
        for wire in reversed(a[1:]):
            builder.cx(wire, a[0])


# Frozen original Pilot schedule for the 45 bilinear terms. Consecutive
# terms with the same pivot share their basis changes.
_TERM_ORDER = (
    34, 19, 38, 4, 43, 31, 39, 16, 11, 8, 33, 20, 6, 9, 32,
    25, 41, 5, 3, 27, 15, 24, 35, 26, 18, 12, 21, 2, 0, 28,
    14, 23, 1, 7, 10, 40, 37, 30, 22, 42, 44, 13, 36, 17, 29,
)
_INPUT_PIVOTS = (
    1, 1, 1, 11, 4, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,
    3, 3, 3, 3, 3, 3, 3, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10,
)
_OUTPUT_PIVOTS = (
    3, 3, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 2, 2, 8, 8, 8, 8, 4, 4, 4, 4, 7, 11, 11,
    11, 11, 7, 7, 7, 7, 7, 8, 8, 8, 8, 8, 8, 3, 3,
)


def _ordered_multiplier():
    gates = GateList()
    previous = [None] * 3

    def toggle(block, pivot, mask):
        shift = DEGREE * block
        for i in range(mask.bit_length()):
            if mask >> i & 1 and i != pivot:
                control, target = (pivot, i) if block == 2 else (i, pivot)
                gates.cx(shift + control, shift + target)

    pivots = zip(_INPUT_PIVOTS, _INPUT_PIVOTS, _OUTPUT_PIVOTS)
    for term, row in zip(_TERM_ORDER, pivots):
        current = list(zip(row, PRODUCTS12[term]))
        for block, (pivot, mask) in enumerate(current):
            old = previous[block]
            if old is None:
                toggle(block, pivot, mask)
            elif old[0] == pivot:
                toggle(block, pivot, old[1] ^ mask)
            else:
                toggle(block, *old)
                toggle(block, pivot, mask)
        a, b, out = row
        gates.ccx(a, DEGREE + b, 2 * DEGREE + out)
        previous = current
    for block, (pivot, mask) in enumerate(previous):
        toggle(block, pivot, mask)
    return gates


_MULTIPLIER = _ordered_multiplier()


def multiply_add(builder, left, right, target):
    """XOR a polynomial-coordinate GF(4096) product into target."""
    _MULTIPLIER.emit(builder, [*left, *right, *target])


def _extension_products():
    for a, b, word in PRODUCTS12:
        yield a, b, word | (word << DEGREE)
        yield a << DEGREE, b << DEGREE, mul(ETA, word)
        yield a | (a << DEGREE), b | (b << DEGREE), word << DEGREE


_EXTENSION_PRODUCTS = tuple(_extension_products())


def extension_multiply_add(builder, left, right, target):
    _xor_product(builder, left, right, target, _EXTENSION_PRODUCTS)


@cache
def _quartic_products(factor):
    return tuple((a, b, COORDS4[mul(factor, word)]) for a, b, word in PRODUCTS4)


def _quartic_mac(builder, left, right, target, factor=1):
    _xor_product(builder, left, right, target, _quartic_products(factor))


def _quartic_square_xor(builder, source, target, factor=1):
    columns = [COORDS4[mul(factor, mul(word, word))] for word in BASIS4]
    linear_xor(builder, source, target, columns)


def _conditional_phase(builder, measurement, word, gate, *wires):
    for bit in _selected(measurement, word):
        builder.push_condition(bit)
        gate(*wires)
        builder.pop_condition()


def extension_product_phase(builder, left, right, measurement):
    """Correct a measurement erasure by the phase of an extension product."""
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            word = extension_mul(1 << i, 1 << j)
            _conditional_phase(builder, measurement, word, builder.cz, a, b)


def _clear_quartic(builder, target, products, squares=()):
    bits = builder.alloc_bits(len(target))
    builder.hmr(target, bits)
    for left, right, factor in products:
        for i, a in enumerate(BASIS4):
            for j, b in enumerate(BASIS4):
                word = COORDS4[mul(factor, mul(a, b))]
                _conditional_phase(builder, bits, word, builder.cz, left[i], right[j])
    for source, factor in squares:
        for i, a in enumerate(BASIS4):
            word = COORDS4[mul(factor, mul(a, a))]
            _conditional_phase(builder, bits, word, builder.z, source[i])
    builder.bit_store(bits, False)
    builder.free(bits)


def _inverse_anf():
    values = [COORDS4[power(linear(x, BASIS4), 14)] for x in range(16)]
    for i in range(4):
        for x in range(16):
            if x >> i & 1:
                values[x] ^= values[x ^ (1 << i)]
    return values


_INVERSE_ANF = _inverse_anf()


def _toggle_word(builder, controls, target, word):
    if not word:
        return
    out = _selected(target, word)
    if len(controls) == 1:
        for wire in out:
            builder.cx(controls[0], wire)
    else:
        for wire in out[1:]:
            builder.cx(out[0], wire)
        builder.ccx(*controls, out[0])
        for wire in reversed(out[1:]):
            builder.cx(out[0], wire)


def _init_inverse4(builder, source, target, scratch):
    # Each cubic monomial contains one of the pairs x0*x1 or x2*x3.
    for mask, word in enumerate(_INVERSE_ANF):
        if 1 <= mask.bit_count() <= 2:
            _toggle_word(builder, _selected(source, mask), target, word)
    for pair in (3, 12):
        a, b = _selected(source, pair)
        builder.init_and(a, b, scratch)
        for i in range(4):
            if not (pair >> i & 1):
                _toggle_word(builder, [scratch, source[i]], target, _INVERSE_ANF[pair | (1 << i)])
        builder.del_and(a, b, scratch)


def _clear_inverse4(builder, source, target):
    bits = builder.alloc_bits(4)
    parity = builder.alloc_bits(1)[0]
    builder.hmr(target, bits)
    for mask, word in enumerate(_INVERSE_ANF):
        if not word:
            continue
        selected = _selected(bits, word)
        for bit in selected:
            builder.cx(bit, parity)
        controls = _selected(source, mask)
        builder.push_condition(parity)
        (builder.z, builder.cz, builder.ccz)[len(controls) - 1](*controls)
        builder.pop_condition()
        for bit in selected:
            builder.cx(bit, parity)
    builder.bit_store(bits, False)
    builder.free(bits)
    builder.free(parity)


@contextmanager
def cubic_inverse_factors(builder, source, target=None):
    """Expose cubic adjugate and inverse norm, then erase them by phase correction."""
    p, q, r, norm, inverse_norm = (builder.alloc_qubits(4) for _ in range(5))
    scratch = builder.alloc_qubits(1)
    change_basis(builder, source, TO_CUBIC)
    if target is not None:
        change_basis(builder, target, TO_CUBIC)
    a, b, c = source[:4], source[4:8], source[8:]
    _quartic_square_xor(builder, a, p)
    _quartic_mac(builder, b, c, p, K)
    _quartic_square_xor(builder, c, q, K)
    _quartic_mac(builder, a, b, q)
    _quartic_square_xor(builder, b, r)
    _quartic_mac(builder, a, c, r)
    _quartic_mac(builder, a, p, norm)
    _quartic_mac(builder, b, r, norm, K)
    _quartic_mac(builder, c, q, norm, K)
    _init_inverse4(builder, norm, inverse_norm, scratch[0])
    yield (p, q, r), inverse_norm
    _clear_inverse4(builder, norm, inverse_norm)
    _clear_quartic(builder, norm, ((a, p, 1), (b, r, K), (c, q, K)))
    _clear_quartic(builder, p, ((b, c, K),), ((a, 1),))
    _clear_quartic(builder, q, ((a, b, 1),), ((c, K),))
    _clear_quartic(builder, r, ((a, c, 1),), ((b, 1),))
    for wires in (p, q, r, norm, inverse_norm, scratch):
        builder.free(wires)
    change_basis(builder, source, BASIS12)
    if target is not None:
        change_basis(builder, target, BASIS12)


def inverse_xor(builder, source, target):
    """XOR a GF(4096) inverse into target, with zero mapped to zero."""
    with cubic_inverse_factors(builder, source, target) as (cofactors, inverse_norm):
        for i, cofactor in enumerate(cofactors):
            _quartic_mac(builder, cofactor, inverse_norm, target[4 * i:4 * i + 4])


def _inverse_phase(builder, source, measurement):
    with cubic_inverse_factors(builder, source) as (cofactors, inverse_norm):
        for block, cofactor in enumerate(cofactors):
            for i, a in enumerate(BASIS4):
                for j, b in enumerate(BASIS4):
                    word = linear(COORDS4[mul(a, b)] << (4 * block), BASIS12)
                    _conditional_phase(builder, measurement, word, builder.cz, cofactor[i], inverse_norm[j])


_SQUARE_COLUMNS = tuple(mul(1 << i, 1 << i) for i in range(DEGREE))
_ETA_SQUARE_COLUMNS = tuple(mul(ETA, value) for value in _SQUARE_COLUMNS)
_PRODUCT_COLUMNS = tuple(tuple(mul(1 << i, 1 << j) for j in range(DEGREE)) for i in range(DEGREE))


def _scale_base_word(builder, word, factor, inverse_factor):
    product = builder.alloc_qubits(DEGREE)
    multiply_add(builder, word, factor, product)
    bits = builder.alloc_bits(DEGREE)
    builder.hmr(word, bits)
    for k, bit in enumerate(bits):
        builder.push_condition(bit)
        for i, column in enumerate(_PRODUCT_COLUMNS):
            for j, value in enumerate(column):
                if value >> k & 1:
                    builder.cz(inverse_factor[i], product[j])
        builder.pop_condition()
    builder.bit_store(bits, False)
    builder.free(bits)
    for original, new in zip(word, product):
        builder.cx(new, original)
        builder.cx(original, new)
    builder.free(product)


def invert_extension(builder, wires):
    """Invert a quadratic-extension word in place, preserving zero."""
    a, b = wires[:DEGREE], wires[DEGREE:]
    norm = builder.alloc_qubits(DEGREE)
    inverse_norm = builder.alloc_qubits(DEGREE)
    linear_xor(builder, a, norm, _SQUARE_COLUMNS)
    linear_xor(builder, b, norm, _ETA_SQUARE_COLUMNS)
    multiply_add(builder, a, b, norm)
    inverse_xor(builder, norm, inverse_norm)
    for control, target in zip(b, a):
        builder.cx(control, target)
    _scale_base_word(builder, a, inverse_norm, norm)
    _scale_base_word(builder, b, inverse_norm, norm)

    # The old norm is the inverse of the output norm.
    bits = builder.alloc_bits(DEGREE)
    builder.hmr(norm, bits)
    _inverse_phase(builder, inverse_norm, bits)
    builder.bit_store(bits, False)
    builder.free(bits)
    builder.free(norm)

    bits = builder.alloc_bits(DEGREE)
    builder.hmr(inverse_norm, bits)
    for i, column in enumerate(_PRODUCT_COLUMNS):
        for j, value in enumerate(column):
            _conditional_phase(builder, bits, value, builder.cz, a[i], b[j])
        _conditional_phase(builder, bits, _SQUARE_COLUMNS[i], builder.z, a[i])
        _conditional_phase(builder, bits, _ETA_SQUARE_COLUMNS[i], builder.z, b[i])
    builder.bit_store(bits, False)
    builder.free(bits)
    builder.free(inverse_norm)
