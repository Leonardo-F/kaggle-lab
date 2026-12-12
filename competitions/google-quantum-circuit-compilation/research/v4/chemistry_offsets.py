"""Optimize the DFTHC identity offset near the published energy-gap floor."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.chemistry_research.factorization import (
    IdentityOffsetModel, canonicalize_angle_words, decode_angle_words,
    encode_angle_words, shifted_one_body_base,
)
from phase_audit import sha256


def run(data, bits, gap_guard, stages):
    from verifier.score import evaluate_inputs, load_inputs, passes_accuracy

    system = 'FeMoCo76o113e'
    inputs = load_inputs(system, data)
    words, edges = data['angle_words'].copy(), data['tree_edges']
    n = len(edges) + 1
    vectors = decode_angle_words(words[n:], edges, bits=bits).reshape(data['U'].shape)
    ref = inputs.ref
    base = shifted_one_body_base(ref['oei'], ref['tei'], inputs.S,
                                 electrons=ref['electrons'], beta_1=inputs.beta_1)
    gap_constant = inputs.energy_upper - ref['ecore'] + ref['electrons'] * inputs.beta_1
    model = IdentityOffsetModel(vectors, data['W'], base, gap_constant)
    initial = evaluate_inputs(inputs, words, edges, bits)
    floor = initial['E_gap_floor'] + gap_guard
    offsets = inputs.W
    best = model.evaluate(offsets)
    best_offsets = offsets.copy()
    shape = offsets.shape
    if not np.isclose(best.lambda_eff, initial['lambda_eff'], rtol=1e-8):
        raise ValueError('Published numerical verifier and offset objective disagree')
    summaries = []
    for smooth, limit in stages:
        improved = 0

        def objective(flat):
            values = flat.reshape(shape)
            cost, grad = model.value_gradient(values, smoothing=smooth)
            metrics = model.evaluate(values)
            if metrics.gap < floor:
                # Analytic derivative of the exact trace norm off eigenvalue zero.
                sign = (metrics.eigenvectors * np.sign(metrics.eigenvalues)) @ metrics.eigenvectors.T
                spectrum = (sign[model.i, model.j] * model.scale)
                dg = flat + model.trace_channels - model.channels.T @ spectrum
                violation = floor - metrics.gap
                cost += 1e3 * violation**2
                grad = grad - (2e3 * violation * dg).reshape(shape)
            return cost, grad.ravel()

        def keep(flat):
            nonlocal best, best_offsets, improved
            values = flat.reshape(shape)
            evaluation = model.evaluate(values)
            if evaluation.gap >= floor and evaluation.lambda_eff < best.lambda_eff:
                best = evaluation
                best_offsets = values.copy()
                improved += 1

        solved = minimize(objective, best_offsets.ravel(), method='L-BFGS-B', jac=True, callback=keep,
                          options={'maxiter': limit, 'maxcor': 15, 'ftol': 1e-12, 'gtol': 1e-8})
        keep(solved.x)
        summaries.append(dict(smoothing=smooth, iterations=solved.nit, accepted=improved,
                              success=bool(solved.success), lambda_eff=best.lambda_eff, gap=best.gap))
    new = dict(data)
    new['H2_I'] = best_offsets + data['W'].sum(axis=1)
    first_words = encode_angle_words(best.eigenvectors.T, edges, bits=bits)
    words[:n], _ = canonicalize_angle_words(first_words, edges, bits=bits)
    new['angle_words'] = words
    final_inputs = load_inputs(system, new)
    final = evaluate_inputs(final_inputs, words, edges, bits)
    if not passes_accuracy(final) or final['lambda_eff'] >= initial['lambda_eff']:
        raise ValueError('Offset candidate fails the accuracy or improvement gate')
    return new, dict(initial=initial, final=final, gap_guard=gap_guard, stages=summaries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--bits', type=int, default=12)
    parser.add_argument('--gap-guard', type=float, default=0.005)
    parser.add_argument('--iterations', type=int, default=80)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists() or min(args.gap_guard, args.iterations) <= 0:
        parser.error('Require fresh outputs and positive optimizer parameters')
    with np.load(args.checkpoint, allow_pickle=False) as archive:
        data = {key: archive[key] for key in archive.files}
    candidate, report = run(data, args.bits, args.gap_guard, ((1e-3, args.iterations), (1e-5, args.iterations)))
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, **candidate)
    report.update(input_sha256=sha256(args.checkpoint), output_sha256=sha256(args.output), bits=args.bits)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
