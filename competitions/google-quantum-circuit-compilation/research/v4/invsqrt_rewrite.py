"""Exact gate rewrites on the entire legal Invsqrt input domain."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import time

from phase_audit import MAX_X, WIDTH, sha256

QUBIT = re.compile(r'q(\d+)\Z')
CLASSICAL = re.compile(r'\bb(\d+)\b')


def wire(token):
    return int(QUBIT.fullmatch(token)[1])


def truth_vectors():
    # Represent input x in bit position x-1. Generate via byte operations
    # to avoid a separate huge integer allocation for every set bit.
    import numpy as np
    domain = np.arange(1, MAX_X + 1, dtype=np.uint32)
    return [int.from_bytes(np.packbits((domain >> bit) & 1, bitorder='little').tobytes(), 'little')
            for bit in range(WIDTH)]


def compact_wires(lines, inputs, originals, width):
    """Recycle a scratch slot whenever its Boolean value is identically zero."""
    values = [0] * width
    slots = {index: i for i, index in enumerate(inputs)}
    for index, initial in zip(inputs, originals):
        values[index] = initial
    full = (1 << MAX_X) - 1
    result = []
    peak = len(slots)
    counts = Counter()
    public = set(inputs)
    for line in lines:
        op, *parts = line.split()
        indices = [wire(token) for token in parts if QUBIT.fullmatch(token)]
        if op in ('Z_POW', 'CZ') and any(not values[i] for i in indices):
            counts['zero_phase'] += 1
            continue
        if op == 'CX' and not values[indices[0]]:
            counts['zero_cx'] += 1
            continue
        for index in indices:
            if index not in slots:
                occupied = set(slots.values())
                slots[index] = next(i for i in range(width) if i not in occupied)
                peak = max(peak, slots[index]+1)
        result.append(' '.join([op, *(f'q{slots[wire(token)]}' if QUBIT.fullmatch(token) else token
                                      for token in parts)]))
        if op == 'X':
            values[indices[0]] ^= full
        elif op == 'CX':
            a, t = indices
            values[t] ^= values[a]
        elif op == 'CCX':
            a, b, t = indices
            values[t] ^= values[a] & values[b]
        elif op == 'CSWAP':
            c, a, b = indices
            delta = values[c] & (values[a] ^ values[b])
            values[a] ^= delta
            values[b] ^= delta
        elif op == 'HMR':
            values[indices[0]] = 0
        for index in indices:
            if index not in public and not values[index]:
                slots.pop(index, None)
    return result, peak, dict(counts)


def rewrite(source, target, *, measured=True, compact=True):
    text = source.read_text()
    lines = text.splitlines()
    inputs = [wire(parts[1]) for line in lines if (parts := line.split())[:1] == ['APPEND_TO_REGISTER']]
    registrations = [line for line in lines if line.startswith('REGISTER ')]
    if len(inputs) != WIDTH or len(set(inputs)) != WIDTH or registrations != ['REGISTER r0 "x"']:
        raise ValueError('Expected the 22-bit x register')
    fresh_bit = max((int(match[1]) for match in CLASSICAL.finditer(text)), default=-1) + 1
    width = max(int(i) for i in re.findall(r'\bq(\d+)\b', text)) + 1
    full = (1 << MAX_X) - 1
    values = [0] * width
    originals = truth_vectors()
    for index, initial in zip(inputs, originals):
        values[index] = initial
    result = []
    counts = Counter()

    def xor_wire(index, control, label):
        if index == control:
            raise ValueError('Can only use an independent wire as XOR control')
        result.append(f'CX q{control} q{index}')
        counts[label] += 1

    for line in lines:
        op, *parts = line.split()
        if op == 'X' and len(parts) == 1:
            values[wire(parts[0])] ^= full
        elif op == 'CX' and len(parts) == 2:
            a, t = map(wire, parts)
            values[t] ^= values[a]
        elif op == 'CCX' and len(parts) == 3:
            a, b, t = map(wire, parts)
            ab = values[a] & values[b]
            before, values[t] = values[t], values[t] ^ ab
            if not ab:
                counts['ccx_zero'] += 1
                continue
            if ab == full:
                result.append(f'X q{t}')
                counts['ccx_constant'] += 1
                continue
            if ab == values[a] or ab == values[b]:
                xor_wire(t, a if ab == values[a] else b, 'ccx_control')
                continue
            if before == ab and measured:
                # X-basis measurement resets t and contributes (-1)^(m ab).
                # A CZ on the original controls exactly cancels this sign.
                result.extend((f'HMR q{t} b{fresh_bit}', f'CZ q{a} q{b} if b{fresh_bit}'))
                counts['ccx_measured'] += 1
                continue
            for index, value in enumerate(values):
                if index != t and value == ab:
                    xor_wire(t, index, 'ccx_existing_product')
                    break
            else:
                result.append(line)
            continue
        elif op == 'CSWAP' and len(parts) == 3:
            c, a, b = map(wire, parts)
            swap = values[c] & (values[a] ^ values[b])
            values[a] ^= swap
            values[b] ^= swap
            if not swap:
                counts['cswap_equal'] += 1
                continue
            if swap == values[c]:
                xor_wire(a, c, 'cswap_control')
                result.append(f'CX q{c} q{b}')
                continue
        elif op == 'HMR' and len(parts) == 2:
            values[wire(parts[0])] = 0
        elif op not in ('APPEND_TO_REGISTER', 'REGISTER', 'CZ', 'Z_POW', 'BIT_STORE0', 'BIT_INVERT'):
            raise ValueError(f'Unknown or measurement-dependent basis update: {line}')
        result.append(line)
    if any(values[i] != initial for i, initial in zip(inputs, originals)):
        raise ValueError('Circuit does not preserve x')
    if any(v for i, v in enumerate(values) if i not in inputs):
        raise ValueError('Circuit does not clear scratch')
    final_width = width
    packed = {}
    if compact:
        result, final_width, packed = compact_wires(result, inputs, originals, width)
    with target.open('x') as stream:
        stream.write('\n'.join(result) + '\n')
    return dict(input_sha256=sha256(source), output_sha256=sha256(target),
                legal_input_count=MAX_X, measured_erasures=measured, rewrites=dict(counts),
                wire_recycling=compact, original_qubits=width, final_qubits=final_width,
                removed_zero_gates=packed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--unitary-only', action='store_true')
    parser.add_argument('--no-compact', action='store_true')
    args = parser.parse_args()
    if args.target.exists() or args.report.exists():
        parser.error('Use fresh output paths for the candidate and its report')
    start = time.monotonic()
    report = rewrite(args.source, args.target, measured=not args.unitary_only, compact=not args.no_compact)
    report['seconds'] = time.monotonic() - start
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
