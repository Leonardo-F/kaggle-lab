"""Minimal reversible generic half-degree Bezout prototypes (GF(16), GF(4096)).

Two tiny reversible circuits for the first steps of the even/odd Euclid:

1. ``linear_circuit`` — Bezout of two degree-1 polynomials E=e0+e1 z,
   O=o0+o1 z.  On the generic branch (e1,o1 not both zero and
   Delta = o1*e0 + e1*o0 != 0):

       A = o1/Delta, B = e1/Delta,   A E + B O = 1.

   This is the one-elimination ("2x2") base case of the half-Euclid.
2. ``quadratic_circuit`` — Bezout of E=e0+e1 z+e2 z^2 and O=o0+o1 z
   (two eliminations in the generic branch):

       q1 = e2/o1, r1 = e1 + q1*o0, q2 = o1/r1, r3 = o0 + q2*e0
       A  = q2/r3,  B = 1/r3 + z * (q1*q2/r3)

   Both are implemented as reversible (compute into clean registers; inputs
   untouched; all ancilla measured back to |0> by Kickmix `del_gf2_*`, i.e.
   zero extra Toffolis after the forward computation).

The circuits only promise the generic branch; degenerate/pivot-zero inputs
are outside this minimal prototype (they need the degree-routing that the
full half-degree EEA adds).

Run from the competition directory::

    PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B \
      -m v5.dqi.half_euclid_small
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import kickmix as km

from .field import BinaryField


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


def _writer(sim, names, values, degree):
    """values: list of tuples, one per register in ``names``."""
    for index, name in enumerate(names):
        bits = np.array(
            [[(row[index] >> bit) & 1 for row in values]
             for bit in range(degree)], dtype=bool)
        sim.write_across_shots(name, bits)


def _read(sim, name, degree, batch):
    bits = sim.read_across_shots(name)
    return [sum(int(bits[bit][shot]) << bit for bit in range(degree))
            for shot in range(batch)]


def _named_qubits(circuit):
    named = set()
    for array in circuit.register_data.values():
        try:
            named.update(int(q.id) for q in array)
        except TypeError:
            pass
    return named


def _check_clean(circuit, sim, batch):
    named = _named_qubits(circuit)
    ancilla = [i for i in range(circuit.num_qubits) if i not in named]
    if not ancilla:
        return 0
    bits = sim.read_across_shots([km.q(i) for i in ancilla])
    return int(bits.sum())


def build_linear_circuit(degree: int = 4) -> km.Circuit:
    gf = BinaryField(degree)
    kfield = km.GF2Field(degree)
    b = km.CircuitBuilder()
    e0 = b.create_quantum_register(degree, 'e0')
    e1 = b.create_quantum_register(degree, 'e1')
    o0 = b.create_quantum_register(degree, 'o0')
    o1 = b.create_quantum_register(degree, 'o1')
    a = b.create_quantum_register(degree, 'a')
    bb = b.create_quantum_register(degree, 'b')
    # Delta = o1*e0 + e1*o0
    t1 = b.init_gf2_mul(o1, e0, field=kfield)
    t2 = b.init_gf2_mul(e1, o0, field=kfield)
    delta = b.alloc_qubits(degree)
    b.cx(t1, delta)
    b.cx(t2, delta)
    inv_delta, scaffold = b.init_gf2_inverse_with_scaffold(delta, field=kfield)
    b.init_gf2_mul(o1, inv_delta, target=a, field=kfield)
    b.init_gf2_mul(e1, inv_delta, target=bb, field=kfield)
    # Cleanup (all -- zero extra Toffolis).
    b.del_gf2_inverse_with_scaffold(delta, target=inv_delta,
                                    scaffold=scaffold, field=kfield)
    b.free(inv_delta)
    b.free(scaffold)
    b.cx(t1, delta)
    b.cx(t2, delta)
    b.del_gf2_mul(o1, e0, target=t1, field=kfield)
    b.del_gf2_mul(e1, o0, target=t2, field=kfield)
    b.free(t1)
    b.free(t2)
    b.free(delta)
    return b.finish_circuit()


def build_quadratic_circuit(degree: int = 4) -> km.Circuit:
    gf = BinaryField(degree)
    kfield = km.GF2Field(degree)
    b = km.CircuitBuilder()
    e0 = b.create_quantum_register(degree, 'e0')
    e1 = b.create_quantum_register(degree, 'e1')
    e2 = b.create_quantum_register(degree, 'e2')
    o0 = b.create_quantum_register(degree, 'o0')
    o1 = b.create_quantum_register(degree, 'o1')
    a = b.create_quantum_register(degree, 'a')
    b0 = b.create_quantum_register(degree, 'b0')
    b1 = b.create_quantum_register(degree, 'b1')
    inv_o1, scaf_o1 = b.init_gf2_inverse_with_scaffold(o1, field=kfield)
    q1 = b.init_gf2_mul(e2, inv_o1, field=kfield)
    t = b.init_gf2_mul(q1, o0, field=kfield)
    r1 = b.alloc_qubits(degree)
    b.cx(e1, r1)
    b.cx(t, r1)
    inv_r1, scaf_r1 = b.init_gf2_inverse_with_scaffold(r1, field=kfield)
    q2 = b.init_gf2_mul(o1, inv_r1, field=kfield)
    t2 = b.init_gf2_mul(q2, e0, field=kfield)
    r3 = b.alloc_qubits(degree)
    b.cx(o0, r3)
    b.cx(t2, r3)
    inv_r3, scaf_r3 = b.init_gf2_inverse_with_scaffold(r3, field=kfield)
    b.init_gf2_mul(q2, inv_r3, target=a, field=kfield)
    b.cx(inv_r3, b0)
    b.init_gf2_mul(q1, a, target=b1, field=kfield)
    # Cleanup.
    b.del_gf2_inverse_with_scaffold(r3, target=inv_r3,
                                    scaffold=scaf_r3, field=kfield)
    b.free(inv_r3)
    b.free(scaf_r3)
    b.cx(t2, r3)
    b.cx(o0, r3)
    b.del_gf2_mul(q2, e0, target=t2, field=kfield)
    b.free(t2)
    b.del_gf2_mul(o1, inv_r1, target=q2, field=kfield)
    b.free(q2)
    b.del_gf2_inverse_with_scaffold(r1, target=inv_r1,
                                    scaffold=scaf_r1, field=kfield)
    b.free(inv_r1)
    b.free(scaf_r1)
    b.cx(t, r1)
    b.cx(e1, r1)
    b.del_gf2_mul(q1, o0, target=t, field=kfield)
    b.free(t)
    b.del_gf2_mul(e2, inv_o1, target=q1, field=kfield)
    b.free(q1)
    b.del_gf2_inverse_with_scaffold(o1, target=inv_o1,
                                    scaffold=scaf_o1, field=kfield)
    b.free(inv_o1)
    b.free(scaf_o1)
    b.free(r1)
    b.free(r3)
    return b.finish_circuit()


def linear_bezout(e0, e1, o0, o1, gf):
    delta = gf.mul(o1, e0) ^ gf.mul(e1, o0)
    if delta == 0 or (e1 == 0 and o1 == 0):
        return None
    inv = gf.inv(delta)
    return gf.mul(o1, inv), gf.mul(e1, inv)


def quadratic_bezout(e0, e1, e2, o0, o1, gf):
    if o1 == 0:
        return None
    q1 = gf.mul(e2, gf.inv(o1))
    r1 = e1 ^ gf.mul(q1, o0)
    if r1 == 0:
        return None
    q2 = gf.mul(o1, gf.inv(r1))
    r3 = o0 ^ gf.mul(q2, e0)
    if r3 == 0:
        return None
    a = gf.mul(q2, gf.inv(r3))
    b0 = gf.inv(r3)
    b1 = gf.mul(q1, a)
    return a, b0, b1


def _run_cases(circuit, fields, outputs, cases, degree, batch_size=256,
               seed=0):
    """cases: list of (input_values, expected_output_values)."""
    ok = bad = ancilla_nonzero = 0
    for start in range(0, len(cases), batch_size):
        chunk = cases[start:start + batch_size]
        batch = len(chunk)
        sim = km.Simulator(batch_size=batch, seed=seed + start)
        sim.use_same_registers_as(circuit)
        _writer(sim, fields, [row[0] for row in chunk], degree)
        sim.do(circuit)
        got = [_read(sim, name, degree, batch) for name in outputs]
        got_rows = list(zip(*got))
        restored = list(zip(*[_read(sim, name, degree, batch)
                              for name in fields]))
        ancilla_nonzero += _check_clean(circuit, sim, batch)
        for expected, actual, original, back in zip(
                [row[1] for row in chunk], got_rows,
                [row[0] for row in chunk], restored):
            if actual == expected and back == original:
                ok += 1
            else:
                bad += 1
    return {'cases': len(cases), 'ok': ok, 'bad': bad,
            'ancilla_nonzero': ancilla_nonzero}


def run(degree: int = 4, quadratic_samples: int = 2000,
        seed: int = 20261220) -> dict:
    gf = BinaryField(degree)
    q = gf.q
    rng = random.Random(seed)
    result = {'field_degree': degree}

    linear_circuit = build_linear_circuit(degree)
    linear_cases = []
    if degree == 4:
        for e0 in range(q):
            for e1 in range(q):
                for o0 in range(q):
                    for o1 in range(q):
                        expected = linear_bezout(e0, e1, o0, o1, gf)
                        if expected is not None:
                            linear_cases.append(((e0, e1, o0, o1), expected))
    else:
        while len(linear_cases) < quadratic_samples:
            vals = tuple(rng.randrange(q) for _ in range(4))
            expected = linear_bezout(*vals, gf)
            if expected is not None:
                linear_cases.append((vals, expected))
    linear_check = _run_cases(
        linear_circuit, ['e0', 'e1', 'o0', 'o1'], ['a', 'b'],
        linear_cases, degree)
    result['linear'] = {
        'qubits': linear_circuit.num_qubits,
        'toffoli_like': sum(
            dict(linear_circuit.operation_statistics()).get(name, 0)
            for name in ('CCX', 'CCZ', 'CSWAP')),
        'manual_cost': {'gf_mul': 4, 'gf_inv': 1},
        'check': linear_check,
    }

    quadratic_circuit = build_quadratic_circuit(degree)
    quad_cases = []
    while len(quad_cases) < quadratic_samples:
        e = [rng.randrange(q) for _ in range(3)]
        o = [rng.randrange(q) for _ in range(2)]
        expected = quadratic_bezout(e[0], e[1], e[2], o[0], o[1], gf)
        if expected is not None:
            quad_cases.append(((e[0], e[1], e[2], o[0], o[1]), expected))
    quad_check = _run_cases(
        quadratic_circuit, ['e0', 'e1', 'e2', 'o0', 'o1'],
        ['a', 'b0', 'b1'], quad_cases, degree)
    result['quadratic'] = {
        'qubits': quadratic_circuit.num_qubits,
        'toffoli_like': sum(
            dict(quadratic_circuit.operation_statistics()).get(name, 0)
            for name in ('CCX', 'CCZ', 'CSWAP')),
        'manual_cost': {'gf_mul': 6, 'gf_inv': 3},
        'check': quad_check,
    }
    result['all_pass'] = (
        linear_check['bad'] == 0 and linear_check['ancilla_nonzero'] == 0 and
        quad_check['bad'] == 0 and quad_check['ancilla_nonzero'] == 0)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quadratic-samples', type=int, default=2000)
    parser.add_argument('--output', type=Path,
                        default=RESULTS / 'half_euclid_small_results.json')
    args = parser.parse_args()
    out = {'gf16': run(4, args.quadratic_samples)}
    out['gf4096'] = run(12, args.quadratic_samples)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'output': str(args.output),
        'gf16': {key: {k: val[k] for k in ('qubits', 'toffoli_like', 'manual_cost')}
                 for key, val in [('linear', out['gf16']['linear']),
                                  ('quadratic', out['gf16']['quadratic'])]},
        'gf16_all_pass': out['gf16']['all_pass'],
        'gf4096_all_pass': out['gf4096']['all_pass'],
        'gf16_checks': {
            'linear': out['gf16']['linear']['check'],
            'quadratic': out['gf16']['quadratic']['check']},
        'gf4096_checks': {
            'linear': out['gf4096']['linear']['check'],
            'quadratic': out['gf4096']['quadratic']['check']},
    }, indent=2))


if __name__ == '__main__':
    main()
