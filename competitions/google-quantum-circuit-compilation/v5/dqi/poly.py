"""Polynomial arithmetic over GF(2^b) used by the V5 DQI numerical model."""

from __future__ import annotations

from typing import Iterable

from .field import BinaryField


def trim(poly: Iterable[int]) -> list[int]:
    out = [int(value) for value in poly]
    while out and out[-1] == 0:
        out.pop()
    return out


def poly_add(left: Iterable[int], right: Iterable[int]) -> list[int]:
    a, b = list(left), list(right)
    out = [0] * max(len(a), len(b))
    for i, value in enumerate(a):
        out[i] ^= value
    for i, value in enumerate(b):
        out[i] ^= value
    return trim(out)


def poly_mul(left: Iterable[int], right: Iterable[int], field: BinaryField) -> list[int]:
    a, b = trim(left), trim(right)
    if not a or not b:
        return []
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if not x:
            continue
        for j, y in enumerate(b):
            if y:
                out[i + j] ^= field.mul(x, y)
    return trim(out)


def poly_divmod(dividend: Iterable[int], divisor: Iterable[int],
                field: BinaryField) -> tuple[list[int], list[int]]:
    a, b = trim(dividend), trim(divisor)
    if not b:
        raise ZeroDivisionError('polynomial division by zero')
    if len(a) < len(b):
        return [], a
    quotient = [0] * (len(a) - len(b) + 1)
    inv_lead = field.inv(b[-1])
    while a and len(a) >= len(b):
        shift = len(a) - len(b)
        coefficient = field.mul(a[-1], inv_lead)
        quotient[shift] = coefficient
        if coefficient:
            for i, value in enumerate(b):
                if value:
                    a[i + shift] ^= field.mul(coefficient, value)
        a = trim(a)
    return trim(quotient), a


def poly_mod(dividend: Iterable[int], modulus: Iterable[int],
             field: BinaryField) -> list[int]:
    return poly_divmod(dividend, modulus, field)[1]


def poly_eval(poly: Iterable[int], z: int, field: BinaryField) -> int:
    value = 0
    for coefficient in reversed(list(poly)):
        value = field.mul(value, z) ^ coefficient
    return value


def poly_derivative(poly: Iterable[int]) -> list[int]:
    """Formal derivative in characteristic two (only odd powers survive)."""
    p = list(poly)
    out = [0] * max(0, len(p) - 1)
    for i in range(1, len(p)):
        if i & 1:
            out[i - 1] = p[i]
    return trim(out)


def poly_extgcd(a: Iterable[int], b: Iterable[int],
                field: BinaryField) -> tuple[list[int], list[int], list[int]]:
    """Return (g, x, y) with x*a + y*b = g (monic gcd not forced)."""
    old_r, r = trim(a), trim(b)
    old_s, s = [1], []
    old_t, t = [], [1]
    while r:
        q, remainder = poly_divmod(old_r, r, field)
        old_r, r = r, remainder
        old_s, s = s, poly_add(old_s, poly_mul(q, s, field))
        old_t, t = t, poly_add(old_t, poly_mul(q, t, field))
    if not old_r:
        return [], old_s, old_t
    lead_inv = field.inv(old_r[-1])
    if lead_inv != 1:
        old_r = [field.mul(value, lead_inv) for value in old_r]
        old_s = [field.mul(value, lead_inv) for value in old_s]
        old_t = [field.mul(value, lead_inv) for value in old_t]
    return old_r, old_s, old_t


def poly_inverse_mod(a: Iterable[int], modulus: Iterable[int],
                     field: BinaryField) -> list[int]:
    """Inverse of ``a`` modulo ``modulus`` (which must be coprime)."""
    g, x, _ = poly_extgcd(a, modulus, field)
    if not g or len(g) != 1 or g[0] == 0:
        raise ValueError('polynomial is not invertible modulo the modulus')
    return poly_mod(x, modulus, field)


def poly_add_into_inplace(dst: list[int], src: Iterable[int]) -> None:
    """Small helper for in-place XOR used by the classical model."""
    for i, value in enumerate(src):
        if i == len(dst):
            dst.append(0)
        dst[i] ^= value
