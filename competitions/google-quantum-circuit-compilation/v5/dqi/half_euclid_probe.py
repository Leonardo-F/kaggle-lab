"""Half-degree Euclid / Psi readout probe for the full-size v5 DQI front end.

Key observation (from the even/odd structure, cf. Gu et al. phase-only
recovery): write the front-end denominator as

    D(z) = E(z)^2 + z * O(z)^2,   E_i = sqrt(D_{2i}),  O_i = sqrt(D_{2i+1}).

In characteristic two D'(z) = O(z)^2.  If A E + B O = 1 then

    Psi = B^2 + z A^2,     Psi * D' == 1  (mod D).

Unlike the one-variable P1 route, this works on the **unpeeled** denominator
D = q_L R of the historical front end: D is squarefree, so gcd(D, D') = 1.
At a root z=alpha^j (error position),

    e_j = N(z) * Psi(z) / (z * D'(z) * POLY(z)) * D'(z)
        = K(z) / (z * POLY(z)),          K = N * Psi  (mod D).

The fixed per-position factor 1/(z*POLY(z)) is a classical scalar and can be
absorbed by a CNOT-only linear map during the scan.  No q_L peeling or error
weight L selection is needed.

This module validates the formula on full-size samples from the ported front
end and counts field operations.  It does not build the reversible EEA
circuit yet.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import kickmix as km

from v5.common.cost import dqi_repetition

from .classical import bm_locator, chien_forney, omega_from_locator
from .field import BinaryField
from .fullsize_frontend import _bits_of
from .numeric import load_official_verifier
from .poly import (
    poly_add, poly_divmod, poly_eval, poly_extgcd, poly_derivative, poly_mod,
    poly_mul, trim,
)
from .frontend import field as ofield
from .frontend import schur


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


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


def _forward_words(forward_path: str | Path, num_samples: int = 4,
                   seed: int = 20261220):
    """Simulate the ported forward front end on official samples and read N,D."""
    module, _, _ = load_official_verifier()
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
    return syndromes, masks, phases, numerator, denominator


def _sqrt_table(gf: BinaryField) -> list[int]:
    return [gf.pow(value, 1 << (gf.degree - 1)) for value in range(gf.q)]


def probe(num_samples: int = 4, seed: int = 20261220,
          forward_path: str | Path = '/tmp/dqi-cleanroom/forward.kmb') -> dict:
    syndromes, masks, phases, numerator, denominator = _forward_words(
        forward_path, num_samples, seed)
    gf = BinaryField(12)
    alpha = gf.primitive
    sqrt = _sqrt_table(gf)
    shots = []
    for shot in range(num_samples):
        sequence = [int(x) for x in syndromes[shot]]
        locator_bm, L = bm_locator(sequence, gf)
        omega_bm = omega_from_locator(locator_bm, sequence, gf)
        positions, values = chien_forney(locator_bm, omega_bm, 4095, gf)
        D = trim([denominator[i][shot] for i in range(len(denominator))])
        N = trim([numerator[i][shot] for i in range(len(numerator))])
        # even / odd square-root halves
        E = trim([sqrt[D[i]] for i in range(0, len(D), 2)])
        O = trim([sqrt[D[i]] for i in range(1, len(D), 2)])
        E2 = poly_mul(E, E, gf)
        zO2 = [0] + poly_mul(O, O, gf)
        eo_ok = trim(poly_add(E2, zO2)) == D
        # Bezout AE + BO = 1
        p_ext = _Proxy(gf)
        g, x, y = poly_extgcd(E, O, p_ext)
        bezout_ok = len(g) == 1 and g[0] != 0
        if bezout_ok:
            inv_g = gf.inv(g[0])
            A = [gf.mul(value, inv_g) for value in x]
            B = [gf.mul(value, inv_g) for value in y]
            # squaring is linear -> no Toffoli cost
            Psi = poly_add(poly_mul(B, B, gf), [0] + poly_mul(A, A, gf))
            p_k = _Proxy(gf)
            P = poly_mul(N, Psi, p_k)
            _, remainder = poly_divmod(P, D, p_k)
            # K is the remainder; remainder check is implicit (divmod returns rem)
            K = remainder
        else:
            Psi = K = []
        # Psi * D' == 1 mod D
        psi_ok = False
        k_ok = 0
        phase = 0
        if bezout_ok:
            Dp = poly_derivative(D)
            psi_ok = poly_divmod(poly_mul(Psi, Dp, gf), D, gf)[1] == [1]
            for position, value in zip(positions, values):
                z = gf.pow(alpha, position)
                denom = gf.mul(z, int(ofield.evaluate(ofield.POLY, z)))
                candidate = gf.mul(poly_eval(K, z, gf), gf.inv(denom))
                k_ok += int(candidate == value)
            for position in positions:
                z = gf.pow(alpha, position)
                val = poly_eval(K, z, gf)
                scaled = gf.mul(
                    val, gf.inv(gf.mul(z, int(ofield.evaluate(ofield.POLY, z)))))
                phase ^= (scaled & int(masks[shot, position])).bit_count() & 1
        shots.append({
            'shot': shot, 'L': L,
            'deg_D': len(D) - 1, 'deg_E': len(E) - 1, 'deg_O': len(O) - 1,
            'D_equals_E2_plus_zO2': eo_ok,
            'gcd_constant': bezout_ok,
            'psi_Dprime_eq_1_mod_D': psi_ok,
            'K_values_match': k_ok,
            'num_roots': len(positions),
            'phase': phase, 'official_phase': int(phases[shot]),
            'phase_ok': phase == int(phases[shot]),
            'extgcd_mul': p_ext.n_mul, 'extgcd_inv': p_ext.n_inv,
            'K_mul': p_k.n_mul if bezout_ok else 0,
            'K_mod_mul': 0,
        })
    return {
        'scope': 'half-degree Euclid Psi formula on unpeeled full-size D,N',
        'forward_circuit': str(forward_path),
        'num_samples': num_samples, 'seed': seed,
        'per_shot': shots,
        'all_pass': all(s['D_equals_E2_plus_zO2'] and s['gcd_constant'] and
                        s['psi_Dprime_eq_1_mod_D'] and
                        s['K_values_match'] == s['num_roots'] and
                        s['phase_ok'] for s in shots),
    }


def projection(probe_result: dict, forward_T: int = 245964,
               scan_T_per_position: int = 11,
               target: float = 0.877e12) -> dict:
    """Project a full-size circuit if the half-degree pass were implemented."""
    rows = probe_result['per_shot']
    ext = [r['extgcd_mul'] * 45 + r['extgcd_inv'] * 95 for r in rows]
    kmul = [r['K_mul'] * 45 for r in rows]  # squaring/Psi construction is linear
    mean_ext = float(np.mean(ext))
    mean_kmul = float(np.mean(kmul))
    scan = 4095 * scan_T_per_position
    naive_forward = forward_T + mean_ext + mean_kmul
    total_naive = 2 * naive_forward + scan
    # optimized K via transposed/evaluation method: public outer prefix is
    # 56,736 T forward incl. half-Euclid; use only as an external benchmark,
    # not as our measured value.
    R0 = dqi_repetition(-math.expm1((-128.0) * math.log(2.0) / 102400.0))
    return {
        'status': 'PROJECTION ONLY; reversible EEA/Psi circuit not built',
        'forward_front_end_T': forward_T,
        'mean_extgcd_T_equiv_old_prices': mean_ext,
        'mean_K_construction_T_equiv_old_prices': mean_kmul,
        'scan_T': scan,
        'naive_total_T': total_naive,
        'naive_cost_Q957': R0 * 957 ** 2 * total_naive,
        'target_cost': target,
        'target_T_at_Q957': target / (R0 * 957 ** 2),
        'note': 'Our measured half-Euclid part ~= public 44,470T; the naive K=N*Psi '
                'mod D costs ~2,400 field mults (~108k T). Reaching ~0.73e12 needs '
                'a transposed/evaluation product K (~12k T) as in the public outer prefix.',
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--forward', type=Path,
                        default='/tmp/dqi-cleanroom/forward.kmb')
    parser.add_argument('--samples', type=int, default=4)
    parser.add_argument('--output', type=Path,
                        default=RESULTS / 'half_euclid_probe.json')
    args = parser.parse_args()
    result = probe(args.samples, forward_path=args.forward)
    result['projection'] = projection(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'output': str(args.output),
        'all_pass': result['all_pass'],
        'projection': result['projection'],
    }, indent=2))


if __name__ == '__main__':
    main()
