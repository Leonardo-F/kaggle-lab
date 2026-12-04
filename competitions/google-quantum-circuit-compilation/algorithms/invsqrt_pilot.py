"""Generate the Invsqrt V2.10 Pilot phase oracle from its numeric fit."""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, localcontext
import math
from pathlib import Path

import numpy as np

from .invsqrt_model import MAX_X


WIDTH = MAX_X.bit_length()
TOP = WIDTH - 1
ADDRESS_BITS = 10
RESIDUAL_BITS = TOP - ADDRESS_BITS
FRACTION_BITS = 27
GUARD_BITS = 2
CORRECTION_BITS = 4
ERASE_SPLIT_OFFSET = -1


def _row_value(coefficient: int, residual: np.ndarray) -> np.ndarray:
    """Evaluate the fixed-point product with each selected row rounded separately."""
    result = np.zeros_like(residual)
    for bit in range(RESIDUAL_BITS):
        shift = bit + GUARD_BITS - RESIDUAL_BITS
        row = coefficient << shift if shift >= 0 else (coefficient + (1 << (-shift - 1))) >> -shift
        result += ((residual >> bit) & 1) * row
    return result


def _fit_coefficients() -> tuple[list[int], list[int], list[int]]:
    """Fit adjacent affine intervals that share an intercept and primary slope."""
    interval_count = 1 << ADDRESS_BITS
    block = interval_count >> (1 + CORRECTION_BITS)
    step = 1 / interval_count
    scale = 1 << FRACTION_BITS
    guard_scale = 1 << GUARD_BITS
    mantissas = np.arange(1 << RESIDUAL_BITS, dtype=np.int64)
    offsets = mantissas / (1 << TOP)
    intercepts, slopes, corrections = [], [], []
    # Table order follows the leading-zero parity. TOP is odd, so even
    # leading-zero counts correspond to odd input exponents.
    for parity_scale in (2, 1):
        def scaled_value(mantissa: float) -> float:
            return scale / math.sqrt(mantissa * parity_scale)

        parity_corrections = []
        for group in range(1 << CORRECTION_BITS):
            midpoint = 1 + (2 * group * block + block) / interval_count
            parity_corrections.append(round(
                scaled_value(midpoint) - 2 * scaled_value(midpoint + step)
                + scaled_value(midpoint + 2 * step)
            ))
        corrections.extend(parity_corrections)

        for even in range(0, interval_count, 2):
            start = 1 + even / interval_count
            even_root = np.sqrt((start + offsets) * parity_scale)
            odd_root = np.sqrt((start + step + offsets) * parity_scale)
            even_target, odd_target = scale / even_root, scale / odd_root
            nominal_slope = round(scaled_value(start) - scaled_value(start + step))
            correction = _row_value(parity_corrections[even // (2 * block)], mantissas)
            best = (math.inf, 0, 0)
            for slope in range(nominal_slope - 5, nominal_slope + 6):
                drop = _row_value(slope, mantissas)
                odd_drop = (drop - correction) / guard_scale
                even_drop = drop / guard_scale
                ideal_even = even_target + even_drop
                ideal_odd = odd_target + slope + odd_drop
                midpoint = round((min(ideal_even.min(), ideal_odd.min())
                                  + max(ideal_even.max(), ideal_odd.max())) / 2)
                for intercept in (midpoint - 1, midpoint, midpoint + 1):
                    even_error = np.max(np.abs((intercept - even_drop) * even_root / scale - 1))
                    odd_error = np.max(np.abs((intercept - slope - odd_drop) * odd_root / scale - 1))
                    best = min(best, (float(max(even_error, odd_error)), intercept, slope))
            _, intercept, slope = best
            intercepts.append(intercept)
            slopes.append(slope)
    return intercepts, slopes, corrections


class _Compiler:
    """Emit Kickmix operations with deterministic reuse of cleared qubits."""

    def __init__(self):
        self.lines: list[str] = []
        self.live: set[int] = set()
        self.next_wire = 0

    def allocate(self, count: int) -> list[int]:
        wires = []
        for _ in range(count):
            wire = next((i for i in range(self.next_wire) if i not in self.live), self.next_wire)
            self.next_wire = max(self.next_wire, wire + 1)
            self.live.add(wire)
            wires.append(wire)
        return wires

    def free(self, wires: list[int]) -> None:
        for wire in wires:
            self.live.remove(wire)

    def gate(self, name: str, *wires: int) -> None:
        self.lines.append(name + ' ' + ' '.join(f'q{wire}' for wire in wires))

    def _measure(self, wire: int, bit: int) -> None:
        self.lines.append(f'HMR q{wire} b{bit}')

    def _correct_phase(self, left: int, right: int, bit: int) -> None:
        self.lines.append(f'CZ q{left} q{right} if b{bit}')

    def _erase_and(self, left: int, right: int, target: int) -> None:
        self._measure(target, 0)
        self._correct_phase(left, right, 0)

    def flip_if_zero(self, wires: list[int], flag: int) -> None:
        for wire in wires:
            self.gate('X', wire)
        if len(wires) == 1:
            self.gate('CX', wires[0], flag)
        else:
            scratch = self.allocate(len(wires) - 2)
            prefix = scratch + [flag]
            self.gate('CCX', wires[0], wires[1], prefix[0])
            for bit in range(2, len(wires)):
                self.gate('CCX', prefix[bit - 2], wires[bit], prefix[bit - 1])
            for i in reversed(range(len(scratch))):
                left, right = (wires[0], wires[1]) if i == 0 else (scratch[i - 1], wires[i + 1])
                self._erase_and(left, right, scratch[i])
            self.free(scratch)
        for wire in wires:
            self.gate('X', wire)

    def rotate(self, wires: list[int], shift: int, control: int) -> None:
        visited = set()
        for root in range(len(wires)):
            if root in visited:
                continue
            visited.add(root)
            index = (root + shift) % len(wires)
            while index != root:
                self.gate('CSWAP', control, wires[root], wires[index])
                visited.add(index)
                index = (index + shift) % len(wires)

    def _walk_address(
        self, address: list[int], emit: Callable[[int, int, int | None], bool]
    ) -> None:
        """Traverse address bits high to low. Stop at any subtree handled by emit."""
        scratch = self.allocate(len(address) - 1)

        def visit(depth: int, start: int, enable: int | None) -> None:
            size = 1 << (len(address) - depth)
            if emit(start, size, enable):
                return
            bit = address[-1 - depth]
            self.gate('X', bit)
            if enable is None:
                visit(depth + 1, start, bit)
                self.gate('X', bit)
                visit(depth + 1, start + size // 2, bit)
            else:
                flag = scratch[depth - 1]
                self.gate('CCX', enable, bit, flag)
                self.gate('X', bit)
                visit(depth + 1, start, flag)
                # Toggle the left-child flag into the right-child flag in place.
                self.gate('CX', enable, flag)
                visit(depth + 1, start + size // 2, flag)
                self._erase_and(enable, bit, flag)

        visit(0, 0, None)
        self.free(scratch)

    def lookup(self, address: list[int], words: list[int], target: list[int]) -> None:
        def emit(start: int, size: int, enable: int | None) -> bool:
            word = words[start]
            if any(value != word for value in words[start + 1:start + size]):
                return False
            for bit, wire in enumerate(target):
                if (word >> bit) & 1:
                    if enable is None:
                        self.gate('X', wire)
                    else:
                        self.gate('CX', enable, wire)
            return True

        self._walk_address(address, emit)

    def record_and_free(self, wires: list[int], first_bit: int) -> None:
        for bit, wire in enumerate(wires, first_bit):
            self._measure(wire, bit)
        self.free(wires)

    def undo_lookup_phase(self, address: list[int], words: list[int], width: int) -> None:
        """Cancel the phase from measuring a lookup payload into bits 1..width."""
        split = len(address) // 2 + ERASE_SPLIT_OFFSET
        low, high = address[:split], address[split:]
        flags = self.allocate(1 << split)
        start = len(self.lines)
        self.gate('X', flags[0])
        for bit, wire in enumerate(low):
            for i in range(1 << bit):
                left, right = flags[i], flags[i + (1 << bit)]
                self.gate('CCX', left, wire, right)
                self.gate('CX', right, left)
        unary_expansion = self.lines[start:]
        parity_bit = width + 1

        def emit(start: int, size: int, enable: int | None) -> bool:
            if size != 1:
                return False
            assert enable is not None
            for i, flag in enumerate(flags):
                word = words[(start << split) | i]
                if word:
                    self.lines.append(f'BIT_STORE0 b{parity_bit}')
                    for bit in range(width):
                        if (word >> bit) & 1:
                            self.lines.append(f'BIT_INVERT b{parity_bit} if b{bit + 1}')
                    self._correct_phase(enable, flag, parity_bit)
            return True

        self._walk_address(high, emit)
        self.lines.extend(reversed(unary_expansion))
        self.free(flags)

    def _rounded_row(
        self, source: list[int], target: list[int], shift: int, control: int, subtract: bool
    ) -> None:
        rounding_bit = source[-shift - 1] if -len(source) < shift < 0 else None
        source = source[max(0, -shift):]
        if not source:
            return
        target = target[max(0, shift):]
        if subtract:
            for bit in target:
                self.gate('X', bit)
        carries = self.allocate(len(target) - 1)
        source_bits = source + [None] * (len(target) - len(source))
        sum_bits = list(zip(source_bits, target, [rounding_bit] + carries, strict=True))
        carry_steps = list(zip(sum_bits[:-1], carries, strict=True))

        for (a, b, carry_in), carry_out in carry_steps:
            if a is None:
                if carry_in is not None:
                    self.gate('CCX', b, carry_in, carry_out)
            elif carry_in is None:
                self.gate('CCX', a, b, carry_out)
            else:
                # Majority(a, b, c) = a XOR ((a XOR b) AND (a XOR c)).
                self.gate('CX', a, b)
                self.gate('CX', a, carry_in)
                self.gate('CCX', b, carry_in, carry_out)
                self.gate('CX', a, carry_out)
                self.gate('CX', a, carry_in)
                self.gate('CX', a, b)

        for a, b, carry_in in sum_bits:
            if a is not None and carry_in is not None:
                self.gate('CX', a, carry_in)
                self.gate('CCX', control, carry_in, b)
                self.gate('CX', a, carry_in)
            else:
                term = a if a is not None else carry_in
                if term is not None:
                    self.gate('CCX', control, term, b)

        # Express each carry in terms of the updated target b and the control,
        # then use those terms to correct its measurement phase from high to low.
        for (a, b, carry_in), carry_out in reversed(carry_steps):
            self._measure(carry_out, 0)
            for left, right in ((a, b), (a, carry_in), (b, carry_in), (control, a), (control, carry_in)):
                if left is not None and right is not None:
                    self._correct_phase(left, right, 0)
        self.free(carries)
        if subtract:
            for bit in target:
                self.gate('X', bit)

    def apply_phase(self, wires: list[int], exponent: list[int], precision: int, negative=False) -> None:
        extra = self.allocate(TOP // 2)
        scaled = wires + extra
        for bit, control in enumerate(exponent):
            self.rotate(scaled, 1 << bit, control)
        denominator = precision + TOP // 2
        with localcontext() as context:
            context.prec = 100
            for bit, wire in enumerate(scaled[:denominator]):
                angle = format(Decimal(2) ** (1 + bit - denominator), 'f')
                if '.' not in angle:
                    angle += '.0'
                self.lines.append(f'Z_POW q{wire} {"-" if negative else ""}{angle}')
        for bit in reversed(range(len(exponent))):
            self.rotate(scaled, -(1 << bit), exponent[bit])
        self.free(extra)

    def apply_product_phase(
        self, coefficients: list[int], factors: list[int], exponent: list[int], *, negative=False
    ) -> None:
        # The extra factor bit in the primary product accounts for the odd interval's
        # full slope drop. The correction product uses only the residual fraction.
        acc = self.allocate(len(coefficients) + GUARD_BITS + len(factors) - RESIDUAL_BITS)
        for i, control in enumerate(factors):
            self._rounded_row(coefficients, acc, i + GUARD_BITS - RESIDUAL_BITS, control, subtract=False)
        self.apply_phase(acc, exponent, FRACTION_BITS + GUARD_BITS, negative)
        for i in reversed(range(len(factors))):
            self._rounded_row(coefficients, acc, i + GUARD_BITS - RESIDUAL_BITS, factors[i], subtract=True)
        self.free(acc)

    def kmx(self, inputs: list[int]) -> str:
        registers = [f'APPEND_TO_REGISTER q{wire} r0' for wire in inputs]
        return '\n'.join(registers + ['REGISTER r0 "x"'] + self.lines) + '\n'


def _compile_pilot() -> str:
    intercepts, slopes, corrections = _fit_coefficients()
    compiler = _Compiler()
    x = compiler.allocate(WIDTH)
    leading_zeros = compiler.allocate(TOP.bit_length())
    exponent = leading_zeros[1:]
    stages = [(1 << i, leading_zeros[i]) for i in reversed(range(len(leading_zeros)))]
    for shift, flag in stages:
        compiler.flip_if_zero(x[-shift:], flag)
        compiler.rotate(x, shift, flag)

    # The top normalized bit is a known 1 on legal inputs. Borrow it to hold
    # the leading-zero parity and reuse the original parity wire as scratch.
    parity, normalized_top = leading_zeros[0], x[TOP]
    compiler.gate('X', normalized_top)
    compiler.gate('CX', parity, normalized_top)
    compiler.gate('CX', normalized_top, parity)
    compiler.free([parity])

    address = x[RESIDUAL_BITS + 1:TOP] + [normalized_top]
    intercept_reg = compiler.allocate(max(intercepts).bit_length())
    slope_reg = compiler.allocate(max(slopes).bit_length())
    intercept_width = len(intercept_reg)
    words = [a | (d << intercept_width) for a, d in zip(intercepts, slopes, strict=True)]
    compiler.lookup(address, words, intercept_reg + slope_reg)

    # Apply (intercept - primary drop + odd-interval correction) as separate
    # phases so the product accumulator only needs to hold the smaller drops.
    compiler.apply_phase(intercept_reg, exponent, FRACTION_BITS)
    compiler.record_and_free(intercept_reg, 1)
    compiler.apply_product_phase(slope_reg, x[:RESIDUAL_BITS + 1], exponent, negative=True)
    compiler.record_and_free(slope_reg, 1 + intercept_width)
    compiler.undo_lookup_phase(address, words, intercept_width + len(slope_reg))

    address = [x[RESIDUAL_BITS]] + x[TOP - CORRECTION_BITS:TOP] + [normalized_top]
    words = [value for correction in corrections for value in (0, correction)]
    correction_reg = compiler.allocate(max(corrections).bit_length())
    compiler.lookup(address, words, correction_reg)
    compiler.apply_product_phase(correction_reg, x[:RESIDUAL_BITS], exponent)
    compiler.record_and_free(correction_reg, 1)
    compiler.undo_lookup_phase(address, words, len(correction_reg))

    parity = compiler.allocate(1)[0]
    compiler.gate('CX', normalized_top, parity)
    compiler.gate('CX', parity, normalized_top)
    compiler.gate('X', normalized_top)
    stages[-1] = (1, parity)
    for shift, flag in reversed(stages):
        compiler.rotate(x, -shift, flag)
        compiler.flip_if_zero(x[-shift:], flag)
    compiler.free([parity] + exponent)
    return compiler.kmx(x)


def build_pilot(output: Path) -> None:
    """Write the canonical Invsqrt V2.10 circuit in Kickmix binary format."""
    import kickmix as km

    circuit = km.Circuit(_compile_pilot())
    output.parent.mkdir(parents=True, exist_ok=True)
    circuit.to_file(output, format='kmb')
