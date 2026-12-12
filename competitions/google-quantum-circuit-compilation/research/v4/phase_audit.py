"""Replay a saved Invsqrt circuit against the published fixed-point specification."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from math import isqrt, log2, pi
from pathlib import Path
import time

import kickmix as km
import numpy as np

MAX_X = 3 * (2**10 - 2)**2
WIDTH = 22
TURN = 1 << 64
MAX_BATCH = 4096


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def replay_block(job):
    path, first, last, repeats, seed = job
    circuit = km.Circuit.from_file(path)
    if set(circuit.register_data) != {'x'} or len(circuit.register_data['x']) != WIDTH:
        raise ValueError('Expected exactly one 22-bit x register')
    public = list(circuit.register_data['x'])
    scratch = [km.q(i) for i in range(circuit.num_qubits) if km.q(i) not in public]
    sim = km.Simulator(batch_size=MAX_BATCH, seed=seed, counting_operations=True)
    sim.use_same_registers_as(circuit)
    phase_errors = state_errors = toffoli = t_like = rotations = 0
    minimum_margin, tight_x = TURN, None
    worst_ratio, worst_x = 0, None
    for start in range(first, last, MAX_BATCH // repeats):
        values = np.repeat(np.arange(start, min(start + MAX_BATCH // repeats, last)), repeats)
        count = len(values)
        if count != sim.batch_size:
            short_sim = km.Simulator(batch_size=count, seed=seed+start, counting_operations=True)
            short_sim.use_same_registers_as(circuit)
        else:
            short_sim = sim
        short_sim.clear_for_shot()
        short_sim.clear_operation_statistics()
        input_bits = ((values >> np.arange(WIDTH)[:, None]) & 1).astype(bool)
        short_sim.write_across_shots(public, input_bits)
        short_sim.do(circuit)
        wrong_state = (short_sim.read_across_shots(public) != input_bits).any(axis=0)
        if scratch:
            wrong_state |= short_sim.read_across_shots(scratch).any(axis=0)
        state_errors += np.count_nonzero(wrong_state)
        stats = short_sim.operation_statistics()
        toffoli += stats.num_toffoli_like
        t_like += stats.num_t_like
        rotations += sum(value for level, value in stats.z_pow_clifford_hierarchy_counts.items() if level > 3)
        for index in range(0, count, repeats):
            x = int(values[index])
            target = isqrt((1 << 130) // x) // 2
            tolerance = isqrt((1 << 80) // x)
            for shot in range(index, index + repeats):
                phase = short_sim.read_shot_phase(shot)
                phase_fixed = (phase.numerator << 63) // phase.denominator
                error = (phase_fixed - target) % TURN
                error = min(error, TURN - error)
                margin = tolerance - error
                phase_errors += margin < 0
                if margin < minimum_margin:
                    minimum_margin, tight_x = margin, x
                ratio = error / tolerance
                if ratio > worst_ratio:
                    worst_ratio, worst_x = ratio, x
    return dict(phase_errors=phase_errors, state_errors=int(state_errors), toffoli=toffoli,
                t_like=t_like, rotations=rotations, minimum_margin=minimum_margin, tight_x=tight_x,
                worst_ratio=worst_ratio, worst_x=worst_x)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('circuit', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--shots', type=int, default=1, choices=(1, 2, 4, 8, 16, 32, 64))
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--first', type=int, default=1)
    parser.add_argument('--last', type=int, default=MAX_X)
    args = parser.parse_args()
    if not 1 <= args.first <= args.last <= MAX_X or args.workers < 1:
        parser.error('Require a nonempty legal input interval and positive worker count')
    if args.report.exists():
        parser.error('Report path already exists')
    start = time.monotonic()
    size = (args.last - args.first + args.workers) // args.workers
    jobs = [(args.circuit, first, min(first + size, args.last + 1), args.shots, args.seed+i)
            for i, first in enumerate(range(args.first, args.last+1, size))]
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        blocks = list(executor.map(replay_block, jobs))
    shots = (args.last - args.first + 1) * args.shots
    errors = {k: sum(v[k] for v in blocks) for k in ('phase_errors', 'state_errors')}
    margin_record = min(blocks, key=lambda x: x['minimum_margin'])
    worst_record = max(blocks, key=lambda x: x['worst_ratio'])
    margin = margin_record['minimum_margin'] / TURN
    means = {k: sum(b[k] for b in blocks) / shots for k in ('toffoli', 't_like', 'rotations')}
    qubits = km.Circuit.from_file(args.circuit).num_qubits
    synth = 0 if not means['rotations'] else (
        means['rotations'] * (.56 * log2(means['rotations'] / (pi * margin)) + 5.3)
        if margin > 0 else None
    )
    cost = qubits * (means['toffoli'] + (means['t_like'] + synth) / 4) if (
        synth is not None and not any(errors.values())
    ) else None
    report = dict(circuit_sha256=sha256(args.circuit), qubits=qubits,
                  scope='Independent Kickmix replay with published phase and cost formulas',
                  first_input=args.first, last_input=args.last, shots_per_input=args.shots, shots=shots,
                  seed=args.seed, workers=args.workers, seconds=time.monotonic()-start,
                  min_turn_margin=margin, tight_x=margin_record['tight_x'],
                  worst_error_over_tolerance=worst_record['worst_ratio'], worst_x=worst_record['worst_x'],
                  mean_gate_counts=means, paper_formula_cost=cost, **errors)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))
    return int(any(errors.values()))


if __name__ == '__main__':
    raise SystemExit(main())
