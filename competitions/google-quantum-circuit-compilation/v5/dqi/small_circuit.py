"""GF(16), m=15, n=4, l=2 reversible DQI prototype for the V5 readout design.

The circuit implements the full official interface (registers S0..S3 and
classical masks E0..E14) and uses the amortized preimage readout:

  * build the homogeneous radius-2 locator D + L z + M z^2 from the four
    syndromes, with the official zero-syndrome / weight-one branch;
  * compute g = D/L (0 -> 0), a = g*S1, b = g*S2 + S1, so that P(z) = a + b z
    equals the error value at every locator root;
  * Chien-scan z = alpha^{-j}: one root test + linear P evaluation + a
    classical-mask-controlled CZ-like phase per bit (all non-zero-test gates
    are Clifford);
  * undo the precomputation with Kickmix's measurement-based `del_*`
    primitives (zero-Toffoli uncompute) and leave S0..S3 and all ancillas
    restored.

This is the small-domain version of the P = Omega * (Lambda')^{-1} mod Lambda
readout.  It is deliberately independent of the legacy DQI generators.
"""

from __future__ import annotations

from pathlib import Path

import kickmix as km

from .field import BinaryField


M = 15
N = 4
DEGREE = 4
R = 6
MAX_ERRORS = 2


def _xor_linear(builder: km.CircuitBuilder, source, target,
                images: list[int]) -> None:
    """target ^= image(source) for a GF(2)-linear map given by basis images."""
    for bit, wire in enumerate(source):
        mask = images[bit]
        for out_bit, out_wire in enumerate(target):
            if (mask >> out_bit) & 1:
                builder.cx(wire, out_wire)


def _build() -> km.Circuit:
    gf = BinaryField(DEGREE)
    kfield = km.GF2Field(DEGREE)
    sq = gf.square_images
    builder = km.CircuitBuilder()
    S = [builder.create_quantum_register(DEGREE, name=f'S{i}') for i in range(N)]
    E = [builder.create_classical_register(DEGREE, name=f'E{j}') for j in range(M)]
    s0, s1, s2, s3 = S

    with builder.mark('locator_products'):
        # D = S1*S3 + S2^2  (registers are S0..S3 = official S_1..S_4)
        D = builder.init_gf2_mul(s0, s2, field=kfield)
        _xor_linear(builder, s1, D, sq)
        # L = S2*S3 + S1*S4
        p23 = builder.init_gf2_mul(s1, s2, field=kfield)
        L = builder.init_gf2_mul(s0, s3, field=kfield)
        builder.cx(p23, L)
        # M = S2*S4 + S3^2
        Mreg = builder.init_gf2_mul(s1, s3, field=kfield)
        _xor_linear(builder, s2, Mreg, sq)

    with builder.mark('weight_one_branch'):
        # If D == 0, use the degree-one locator S1 + S2 z (zero errors stay zero).
        zero = builder.alloc_qubits(1)[0]
        builder.flip_if_equal(D, 0, target=zero)
        builder.ccx(zero, s0, D)   # D ^= [D == 0] * S1
        builder.ccx(zero, s1, L)   # L ^= [D == 0] * S2

    with builder.mark('preimage'):
        inverse_l, scaffold = builder.init_gf2_inverse_with_scaffold(
            L, field=kfield)
        gain = builder.init_gf2_mul(D, inverse_l, field=kfield)
        a = builder.init_gf2_mul(gain, s0, field=kfield)
        b = builder.init_gf2_mul(gain, s1, field=kfield)
        builder.cx(s0, b)  # b = g*S2 + S1, so P(z) = a + b z

    with builder.mark('chien_readout'):
        rval = builder.alloc_qubits(DEGREE)
        root = builder.alloc_qubits(1)[0]
        step = gf.inv(gf.primitive)             # alpha^{-1}
        step2 = gf.mul(step, step)              # alpha^{-2}
        for j in range(M):
            # Root test: rval = D + L z + M z^2.
            builder.cx(D, rval)
            builder.cx(L, rval)
            builder.cx(Mreg, rval)
            builder.flip_if_equal(rval, 0, target=root)
            builder.cx(D, rval)
            builder.cx(L, rval)
            builder.cx(Mreg, rval)
            # Symbol evaluation: reuse the same 4-bit temp for a + b z.
            builder.cx(a, rval)
            builder.cx(b, rval)
            for bit in range(DEGREE):
                # q_qubit, p_qubit, classical mask bit -> CZ (T-free).
                builder.ccz(root, rval[bit], E[j][bit])
            builder.cx(a, rval)
            builder.cx(b, rval)
            # Uncompute the root flag by recomputing the locator evaluation.
            builder.cx(D, rval)
            builder.cx(L, rval)
            builder.cx(Mreg, rval)
            builder.flip_if_equal(rval, 0, target=root)
            builder.cx(D, rval)
            builder.cx(L, rval)
            builder.cx(Mreg, rval)
            # Advance z -> z * alpha^{-1}; after 15 steps everything is restored.
            builder.gf2_imul(step, target=L, field=kfield)
            builder.gf2_imul(step2, target=Mreg, field=kfield)
            builder.gf2_imul(step, target=b, field=kfield)
        builder.free(rval)
        builder.free(root)

    with builder.mark('cleanup'):
        builder.cx(s0, b)  # b = g*S2
        builder.del_gf2_mul(gain, s0, target=a, field=kfield)
        builder.free(a)
        builder.del_gf2_mul(gain, s1, target=b, field=kfield)
        builder.free(b)
        builder.del_gf2_mul(D, inverse_l, target=gain, field=kfield)
        builder.free(gain)
        builder.del_gf2_inverse_with_scaffold(
            L, target=inverse_l, scaffold=scaffold, field=kfield)
        builder.free(inverse_l)
        builder.free(scaffold)
        # Undo the weight-one branch, then clear its flag.
        builder.ccx(zero, s0, D)
        builder.ccx(zero, s1, L)
        builder.flip_if_equal(D, 0, target=zero)
        builder.free(zero)
        # Restore the three product registers to their original products,
        # then measurement-uncompute those products (zero extra Toffolis).
        _xor_linear(builder, s1, D, sq)
        builder.del_gf2_mul(s0, s2, target=D, field=kfield)
        builder.free(D)
        _xor_linear(builder, s2, Mreg, sq)
        builder.del_gf2_mul(s1, s3, target=Mreg, field=kfield)
        builder.free(Mreg)
        builder.cx(p23, L)
        builder.del_gf2_mul(s0, s3, target=L, field=kfield)
        builder.free(L)
        builder.del_gf2_mul(s1, s2, target=p23, field=kfield)
        builder.free(p23)

    return builder.finish_circuit()


def stats(circuit: km.Circuit) -> dict:
    raw = dict(circuit.operation_statistics())
    toffoli_like = sum(raw.get(name, 0) for name in ('CCX', 'CCZ', 'CSWAP'))
    return {
        'qubits': circuit.num_qubits,
        'bits': circuit.num_bits,
        'toffoli_like': toffoli_like,
        'num_ops': len(circuit),
        'readout_toffoli_per_position': 8,
        'raw': raw,
    }


def build_and_save(path: str | Path) -> dict:
    circuit = _build()
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    circuit.to_file(output, format='kmb')
    result = stats(circuit)
    result['path'] = str(output)
    return result


if __name__ == '__main__':
    import json
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else '/tmp/v5-dqi-small.kmb'
    print(json.dumps(build_and_save(path), indent=2))
