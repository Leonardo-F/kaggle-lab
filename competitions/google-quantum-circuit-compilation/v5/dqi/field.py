"""Small GF(2^b) helper for the V5 DQI clean-room prototypes.

The field modulus and primitive element come from Kickmix, which is also the
gate-level simulator used by the official DQI verifier.  This module is pure
Python and is only used by the numerical/checking code, not by circuit builds.
"""

from __future__ import annotations

import kickmix as km


class BinaryField:
    """GF(2^degree) with a precomputed discrete-log table and zero-safe inverse."""

    def __init__(self, degree: int):
        if degree < 2:
            raise ValueError('degree must be at least 2')
        field = km.GF2Field(degree)
        self.degree = degree
        self.q = 1 << degree
        self.order = self.q - 1
        self.modulus = int(field.modulus)
        self.primitive = int(field.primitive_element)
        self._antilog = [0] * (2 * self.order)
        self._log = [-1] * self.q
        value = 1
        for exponent in range(self.order):
            self._antilog[exponent] = value
            self._antilog[exponent + self.order] = value
            self._log[value] = exponent
            value <<= 1
            if value & self.q:
                value ^= self.modulus
        if len(set(self._antilog[:self.order])) != self.order:
            raise ValueError(f'primitive element is not primitive: {self.primitive}')
        # Basis-bit images of the Frobenius square map (a GF(2)-linear map).
        self.square_images = [self.mul(1 << bit, 1 << bit) for bit in range(degree)]
        self.basis_images = [1 << bit for bit in range(degree)]

    def add(self, a: int, b: int) -> int:
        return a ^ b

    def mul(self, a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return self._antilog[self._log[a] + self._log[b]]

    def square(self, a: int) -> int:
        return self.mul(a, a)

    def pow(self, a: int, exponent: int) -> int:
        if exponent == 0:
            return 1
        if a == 0:
            return 0
        return self._antilog[(self._log[a] * (exponent % self.order)) % self.order]

    def inv(self, a: int) -> int:
        """Multiplicative inverse with the convention ``inv(0) = 0``."""
        if a == 0:
            return 0
        return self._antilog[self.order - self._log[a]]

def inverse_table(field: BinaryField) -> list[int]:
    """Lookup table for the zero-preserving field inverse."""
    return [field.inv(value) for value in range(field.q)]
