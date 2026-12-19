"""Full-size (m=4095) front-end probe for the V5 DQI effort.

This module ports the historical rational-interpolation (Schur) front end
into the ``v5.dqi.frontend`` namespace **for measurement and diagnostics
only**.  It is not a clean-room candidate by itself; the new work is the
P-preimage readout and the exact algebraic relation documented here.

Run from the competition directory::

    V5_OFFICIAL_ROOT=... PYTHONDONTWRITEBYTECODE=1 \
      /tmp/qcc-q1-venv/bin/python -B -m v5.dqi.fullsize_frontend \
      --build-forward /tmp/dqi-fullforward.kmb \
      --output v5/dqi/results/fullsize_frontend_probe.json

Observed relation between the front-end output (N, D) and the standard
Reed--Solomon pair (locator R, evaluator Omega):

* D has roots at z = alpha^j for every error position j (plus spurious
  factors from the fixed quadratic interpolation nodes);
* let L be the number of errors (BM degree).  The spurious factor is
  ``q_L = prod_{t=1,3,5,...; L+t <= 34} QUADS[L+t]`` and both N and D are
  divisible by it;
* R = D / q_L has roots exactly at the error positions and
  ``e_j = Omega(alpha^j) / (alpha^j * R'(alpha^j) * POLY(alpha^j))`` with
  ``Omega = N / q_L``.

The probe verifies this for the first few official samples and also counts
the field operations needed to form the preimage
``P = Omega * (z R' POLY)^{-1} mod R``.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import kickmix as km

from .classical import bm_locator, chien_forney, omega_from_locator
from .field import BinaryField
from .numeric import load_official_verifier
from .poly import (
    poly_derivative, poly_divmod, poly_eval, poly_inverse_mod, poly_mod,
    poly_mul, trim,
)
from .frontend import field as ofield
from .frontend import schur
from .frontend.circuit import _stage, _stages


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


def _forward_stages():
    """Only the front end: samples -> extraction -> selector -> synthesis."""
    yield _stage(schur.emit_samples)
    for i in range(schur.RADIUS - 1):
        yield _stage(schur.emit_extraction, i)
    yield _stage(schur.emit_affine_frames)
    yield _stage(schur.emit_selector)
    for step in schur.SYNTHESIS_STEPS:
        yield _stage(schur.emit_synthesis, step)


def _bits_of(values: list[int], degree: int = 12) -> np.ndarray:
    return np.array([[(int(value) >> bit) & 1 for value in values]
                     for bit in range(degree)], dtype=bool)


def build_forward(path: str | Path) -> dict:
    """Build the full-size forward front-end KMB (Q=957, static T=245,964)."""
    from .frontend.circuit import write_staged_kmb

    output = Path(path)
    start = time.time()
    write_staged_kmb(_forward_stages(), output)
    load = km.Circuit.from_file(output, format='kmb')
    raw = dict(load.operation_statistics())
    toffoli = sum(raw.get(name, 0) for name in ('CCX', 'CCZ', 'CSWAP'))
    return {
        'path': str(output),
        'bytes': output.stat().st_size,
        'build_seconds': round(time.time() - start, 2),
        'qubits': load.num_qubits,
        'bits': load.num_bits,
        'num_ops': len(load),
        'toffoli_like_static': toffoli,
        'raw': raw,
    }


def build_full_baseline(path: str | Path) -> dict:
    """Build the full historical front-end + old readout circuit (Q=957, T=942,378)."""
    from .frontend.circuit import _stages, write_staged_kmb

    output = Path(path)
    start = time.time()
    write_staged_kmb(_stages(), output)
    load = km.Circuit.from_file(output, format='kmb')
    raw = dict(load.operation_statistics())
    return {
        'path': str(output),
        'bytes': output.stat().st_size,
        'build_seconds': round(time.time() - start, 2),
        'qubits': load.num_qubits,
        'bits': load.num_bits,
        'num_ops': len(load),
        'toffoli_like_static': sum(raw.get(name, 0)
                                   for name in ('CCX', 'CCZ', 'CSWAP')),
        'raw': raw,
    }


def forward_stats(path: str | Path) -> dict:
    circuit = km.Circuit.from_file(path, format='kmb')
    raw = dict(circuit.operation_statistics())
    return {
        'qubits': circuit.num_qubits,
        'bits': circuit.num_bits,
        'num_ops': len(circuit),
        'toffoli_like_static': sum(raw.get(name, 0)
                                   for name in ('CCX', 'CCZ', 'CSWAP')),
        'raw': raw,
    }


class _Proxy:
    def __init__(self, field: BinaryField):
        self._field = field
        self.n_mul = 0
        self.n_inv = 0

    def __getattr__(self, name):
        return getattr(self._field, name)

    def mul(self, a: int, b: int) -> int:
        self.n_mul += 1
        return self._field.mul(a, b)

    def inv(self, a: int) -> int:
        self.n_inv += 1
        return self._field.inv(a)


def _q_factor(L: int, gf: BinaryField) -> list[int]:
    """Spurious factor q_L = prod QUADS[L+1], QUADS[L+3], ... (verified below)."""
    q = [1]
    for index in range(L + 1, 35, 2):
        q = poly_mul(q, [int(value) for value in ofield.QUADS[index]], gf)
    return q


def probe_semantics(num_samples: int = 4, seed: int = 20261220,
                    forward_path: str | Path = '/tmp/dqi-fullforward.kmb'
                    ) -> dict:
    module, _, digest = load_official_verifier()
    spec = module.ProblemSpecDQI.benchmark_instance(num_shots=num_samples)
    tables = module.FieldTables(km.GF2Field(spec.degree))
    rng = np.random.default_rng(seed)
    syndromes, masks, phases = module.sample_shots(
        spec, tables, rng, num_samples)
    circuit = km.Circuit.from_file(forward_path, format='kmb')
    simulator = km.Simulator(batch_size=num_samples)
    simulator.use_same_registers_as(circuit)
    for i in range(70):
        simulator.write_across_shots(
            f'S{i}', _bits_of([int(x) for x in syndromes[:, i]]))
    simulator.do(circuit)

    def read_words(indices):
        bits = simulator.read_across_shots([km.q(i) for i in indices])
        return [
            [sum(int(bits[j + k][shot]) << k for k in range(12))
             for shot in range(num_samples)]
            for j in range(0, len(indices), 12)
        ]

    numerator = read_words(schur.NUMERATOR_WIRES)
    denominator = read_words(schur.DENOMINATOR_WIRES)
    gf = BinaryField(12)
    alpha = gf.primitive
    results = []
    counts = []
    for shot in range(num_samples):
        sequence = [int(x) for x in syndromes[shot]]
        locator_bm, L = bm_locator(sequence, gf)
        omega_bm = omega_from_locator(locator_bm, sequence, gf)
        expected_positions, expected_values = chien_forney(
            locator_bm, omega_bm, 4095, gf)
        D = trim([denominator[i][shot] for i in range(len(denominator))])
        N = trim([numerator[i][shot] for i in range(len(numerator))])
        q = _q_factor(L, gf)
        R, rem_d = poly_divmod(D, q, gf)
        omega, rem_n = poly_divmod(N, q, gf)
        der = poly_derivative(R)
        zder = [0] + der
        roots_ok = [
            j for j in range(4095)
            if poly_eval(R, gf.pow(alpha, j), gf) == 0
        ] == expected_positions
        # e_j = Omega(z) / (z R'(z) POLY(z)) at every root; check values.
        values_ok = 0
        for position, value in zip(expected_positions, expected_values):
            z = gf.pow(alpha, position)
            denom = gf.mul(gf.mul(z, poly_eval(der, z, gf)),
                           int(ofield.evaluate(ofield.POLY, z)))
            candidate = gf.mul(poly_eval(omega, z, gf), gf.inv(denom))
            values_ok += int(candidate == value)
        # P1 = Omega * (z R')^{-1} mod R; the fixed classical factor
        # 1/POLY(alpha^j) is a linear (CNOT-only) per-position map during the
        # scan, so it is free in the gate model and omitted from the count.
        proxy = _Proxy(gf)
        a_poly = poly_mod(zder, R, proxy)
        inverse_a = poly_inverse_mod(a_poly, R, proxy)
        P1 = poly_mod(poly_mul(omega, inverse_a, proxy), R, proxy)
        preimage_ok = all(
            gf.mul(poly_eval(P1, gf.pow(alpha, position), gf),
                   gf.inv(int(ofield.evaluate(ofield.POLY,
                                             gf.pow(alpha, position))))) == value
            for position, value in zip(expected_positions, expected_values))
        phase = 0
        for position in expected_positions:
            value = gf.mul(
                poly_eval(P1, gf.pow(alpha, position), gf),
                gf.inv(int(ofield.evaluate(ofield.POLY,
                                          gf.pow(alpha, position)))))
            phase ^= (value & int(masks[shot, position])).bit_count() & 1
        results.append({
            'shot': shot,
            'L': L,
            'degree_D': len(D) - 1,
            'degree_N': len(N) - 1,
            'degree_q': len(q) - 1,
            'q_degrees_expected': 2 * ((34 - L + 1) // 2) if L < 35 else 0,
            'q_divides_D': rem_d == [],
            'q_divides_N': rem_n == [],
            'roots_match': roots_ok,
            'values_ok': values_ok,
            'num_root_positions': len(expected_positions),
            'preimage_ok': preimage_ok,
            'phase': phase,
            'official_phase': int(phases[shot]),
            'phase_ok': phase == int(phases[shot]),
        })
        counts.append({
            'shot': shot, 'p_qq_mul': proxy.n_mul, 'p_inv': proxy.n_inv,
            'p_toffoli_equiv_old_mul45_inv95':
                proxy.n_mul * 45 + proxy.n_inv * 95,
        })
    return {
        'scope': 'full-size forward front-end state vs clean-room BM decoder',
        'forward_circuit': str(forward_path),
        'verifier_sha256': digest,
        'num_samples': num_samples,
        'seed': seed,
        'per_shot': results,
        'field_op_counts_for_P': counts,
        'all_pass': all(r['q_divides_D'] and r['q_divides_N'] and
                        r['roots_match'] and r['preimage_ok'] and r['phase_ok'] and
                        r['degree_q'] == r['q_degrees_expected'] and
                        r['values_ok'] == r['num_root_positions']
                        for r in results),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-forward', type=Path, default=None)
    parser.add_argument('--build-full', type=Path, default=None)
    parser.add_argument('--forward', type=Path, default='/tmp/dqi-fullforward.kmb')
    parser.add_argument('--samples', type=int, default=4)
    parser.add_argument('--output', type=Path,
                        default=RESULTS / 'fullsize_frontend_probe.json')
    args = parser.parse_args()
    start = time.time()
    result = {
        'generated_by': 'v5.dqi.fullsize_frontend',
        'scope': 'historical Schur front-end port; diagnostics for P-preimage integration',
        'build': None,
        'forward_stats': None,
        'semantics': None,
    }
    if args.build_forward is not None:
        result['build'] = build_forward(args.build_forward)
    if args.build_full is not None:
        result['full_baseline_build'] = build_full_baseline(args.build_full)
    if args.forward.is_file():
        result['forward_stats'] = forward_stats(args.forward)
        result['semantics'] = probe_semantics(
            args.samples, forward_path=args.forward)
    result['runtime_seconds'] = round(time.time() - start, 2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'output': str(args.output),
        'build': None if result['build'] is None else {
            k: result['build'][k] for k in
            ('path', 'qubits', 'toffoli_like_static', 'num_ops', 'build_seconds')},
        'forward_stats': None if result['forward_stats'] is None else {
            k: result['forward_stats'][k] for k in
            ('qubits', 'toffoli_like_static', 'num_ops')},
        'semantics_all_pass': None if result['semantics'] is None else
            result['semantics']['all_pass'],
    }, indent=2))


if __name__ == '__main__':
    main()
