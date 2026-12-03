"""Fields, interpolation nodes, and bilinear forms used by the original DQI Pilot."""
from functools import cache, reduce
from operator import xor

DEGREE = 12
ORDER = (1 << DEGREE) - 1
RADIUS = 35
MODULUS = 0x1053


def _log_tables():
    powers = []
    logs = [-1] * (ORDER + 1)
    element = 1
    for exponent in range(ORDER):
        powers.append(element)
        logs[element] = exponent
        element <<= 1
        if element > ORDER:
            element ^= MODULUS
    return powers * 2, logs


POWERS, _LOG = _log_tables()


def mul(a, b):
    return POWERS[_LOG[a] + _LOG[b]] if a and b else 0


def inv(a):
    if not a:
        raise ZeroDivisionError("zero has no field inverse")
    return POWERS[ORDER - _LOG[a]]


def power(a, exponent):
    if not exponent:
        return 1
    return POWERS[(_LOG[a] * exponent) % ORDER] if a else 0


def xor_all(values):
    return reduce(xor, values, 0)


def linear(bits, basis):
    return xor_all(value for i, value in enumerate(basis) if bits >> i & 1)


def _inverse_basis(basis):
    return {linear(i, basis): i for i in range(1 << len(basis))}


# GF(16) = GF(4)[u], and GF(4096) = GF(16)[t] with t^3 = K.
_U = power(2, 273)
_V = power(_U, 5)
_T = power(2, 91)
K = power(_T, 3)
BASIS4 = [1, _V, _U, mul(_V, _U)]
BASIS12 = [mul(value, power(_T, j)) for j in range(3) for value in BASIS4]
COORDS4 = _inverse_basis(BASIS4)
COORDS12 = _inverse_basis(BASIS12)
TO_CUBIC = [COORDS12[1 << i] for i in range(DEGREE)]


def _quartic_products():
    # Three products over GF(4), expanded into nine bit products.
    c = COORDS4[mul(_U, _U)]
    c0 = linear(c & 3, BASIS4[:2])
    c1 = linear(c >> 2, BASIS4[:2])
    for a, b, value in ((1, 1, 1 ^ _V), (2, 2, 1), (3, 3, _V)):
        yield a, b, mul(value, 1 ^ _U)
        yield a << 2, b << 2, mul(value, c0) ^ mul(mul(value, 1 ^ c1), _U)
        yield a ^ (a << 2), b ^ (b << 2), mul(value, _U)


PRODUCTS4 = tuple(_quartic_products())


def _solve(matrix, rhs):
    rows = [list(row) + [value] for row, value in zip(matrix, rhs)]
    for i in range(len(rows)):
        pivot = next(j for j in range(i, len(rows)) if rows[j][i])
        rows[i], rows[pivot] = rows[pivot], rows[i]
        scale = inv(rows[i][i])
        rows[i] = [mul(value, scale) for value in rows[i]]
        for j in range(len(rows)):
            if j != i:
                factor = rows[j][i]
                rows[j] = [a ^ mul(factor, b) for a, b in zip(rows[j], rows[i])]
    return [row[-1] for row in rows]


def _eval_cubic(value, point):
    coords = COORDS12[value]
    a, b, c = (linear((coords >> (4 * j)) & 15, BASIS4) for j in range(3))
    return c if point is None else a ^ mul(b, point) ^ mul(c, mul(point, point))


def _cubic_products():
    # Multiply the cubics' coordinate polynomials at four finite points
    # and at infinity, then interpolate the degree-four product.
    points = (0, 1, _U, _U ^ 1, None)
    matrix = [
        [power(point, j) for j in range(5)] if point is not None else [0, 0, 0, 0, 1]
        for point in points
    ]
    for i, point in enumerate(points):
        column = _solve(matrix, [int(i == j) for j in range(5)])
        output_factor = xor_all(mul(coeff, power(_T, j)) for j, coeff in enumerate(column))
        evaluations = [COORDS4[_eval_cubic(1 << j, point)] for j in range(DEGREE)]
        masks = [sum(((value >> j) & 1) << i for i, value in enumerate(evaluations)) for j in range(4)]
        for a, b, value in PRODUCTS4:
            yield linear(a, masks), linear(b, masks), mul(value, output_factor)


PRODUCTS12 = tuple(_cubic_products())


def _trace(value):
    result = 0
    for _ in range(DEGREE):
        result ^= value
        value = mul(value, value)
    return result


# The quadratic extension is GF(4096)[r] with r^2 + r + ETA = 0.
ETA = next(value for value in range(1, ORDER + 1) if _trace(value) == 1)
NODES = [(1 << DEGREE) | (2 * i) for i in range(RADIUS)]
QUADS = [(ETA ^ mul(2 * i, 2 * i) ^ (2 * i), 1, 1) for i in range(RADIUS)]


def extension_mul(x, y):
    a, b = x & ORDER, x >> DEGREE
    c, d = y & ORDER, y >> DEGREE
    bd = mul(b, d)
    return (mul(a, c) ^ mul(ETA, bd)) | ((mul(a, d) ^ mul(b, c) ^ bd) << DEGREE)


def extension_inv(x):
    a, b = x & ORDER, x >> DEGREE
    inverse_norm = inv(mul(a, a) ^ mul(a, b) ^ mul(ETA, mul(b, b)))
    return mul(a ^ b, inverse_norm) | (mul(b, inverse_norm) << DEGREE)


def evaluate(poly, point, multiply=mul):
    result = 0
    for coefficient in reversed(poly):
        result = multiply(result, point) ^ coefficient
    return result


def polymul(a, b):
    result = [0] * (len(a) + len(b) - 1)
    for i, left in enumerate(a):
        for j, right in enumerate(b):
            result[i + j] ^= mul(left, right)
    return result


POLY = reduce(polymul, QUADS, [1])


@cache
def constant_columns(value):
    return tuple(mul(value, 1 << i) for i in range(DEGREE))


@cache
def lagrange(size):
    """Return the fixed interpolation points and their Lagrange basis."""
    points = [0] + POWERS[:size - 1]
    result = []
    for i, point in enumerate(points):
        poly, denominator = [1], 1
        for j, other in enumerate(points):
            if i != j:
                poly = polymul(poly, [other, 1])
                denominator = mul(denominator, point ^ other)
        result.append((point, [mul(value, inv(denominator)) for value in poly]))
    return result
