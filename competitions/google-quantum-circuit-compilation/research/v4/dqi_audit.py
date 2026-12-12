"""Resume independent DQI replay using the published planted-error distribution."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import time

import kickmix as km
import numpy as np
from scipy.special import betainccinv

from phase_audit import sha256
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.cost_model import dqi_cost
from algorithms.dqi import field
from benchmarking.dqi import _batch_results, _batch_tasks, _checkpoint

BATCH = 256
SYNDROMES = 2 * field.RADIUS


def sample_probabilities():
    q, m, radius = 1 << field.DEGREE, field.ORDER, field.RADIUS
    r = (q - (1 << (field.DEGREE // 2))) // 2
    weights = np.arange(radius + 1)
    diagonal = weights * (q - 2*r) / math.sqrt(r*(q-r))
    upper = np.sqrt(weights[1:] * (m - weights[1:] + 1))
    _, eigenvectors = np.linalg.eigh(np.diag(diagonal) + np.diag(upper, 1) + np.diag(upper, -1))
    return eigenvectors[:, -1]**2


def planes(values):
    return ((values[:, None, :] >> np.arange(field.DEGREE, dtype=np.uint32)[None, :, None]) & 1
            ).reshape(-1, values.shape[-1]).astype(bool)


class Replay:
    def __init__(self, path, stratified=False):
        self.circuit = km.Circuit.from_file(path)
        registers = self.circuit.register_data
        self.syndromes = [q for i in range(SYNDROMES) for q in registers[f'S{i}']]
        self.masks = [bit for i in range(field.ORDER) for bit in registers[f'E{i}']]
        self.scratch = [km.q(i) for i in range(self.circuit.num_qubits) if km.q(i) not in self.syndromes]
        self.probabilities = sample_probabilities()
        self.stratified = stratified
        gates = self.circuit.operation_statistics()
        if gates.z_pow_clifford_hierarchy_counts:
            raise ValueError('DQI sign audit requires an integral half-turn phase gate set')

    def batch(self, task):
        start, sample_seed, sim_seed = task
        rng = np.random.default_rng(sample_seed)
        syndrome = np.zeros((SYNDROMES, BATCH), dtype=np.uint32)
        masks = rng.integers(0, field.ORDER+1, size=(field.ORDER, BATCH), dtype=np.uint32)
        signs = np.empty(BATCH, dtype=bool)
        weights = ((np.arange(start, start+BATCH) % (field.RADIUS+1)) if self.stratified
                   else rng.choice(np.arange(field.RADIUS+1), size=BATCH, p=self.probabilities))
        for shot, weight in enumerate(weights):
            positions = rng.choice(field.ORDER, size=weight, replace=False)
            symbols = rng.integers(1, field.ORDER+1, size=weight)
            signs[shot] = sum((int(masks[pos, shot]) & int(symbol)).bit_count()
                              for pos, symbol in zip(positions, symbols)) & 1
            for pos, symbol in zip(positions.tolist(), symbols.tolist()):
                values = [field.mul(symbol, field.POWERS[((i+1)*pos) % field.ORDER])
                          for i in range(SYNDROMES)]
                syndrome[:, shot] ^= np.asarray(values, dtype=np.uint32)
        sim = km.Simulator(batch_size=BATCH, seed=sim_seed, counting_operations=True)
        sim.use_same_registers_as(self.circuit)
        inputs = planes(syndrome)
        sim.write_across_shots(self.syndromes, inputs)
        sim.write_across_shots(self.masks, planes(masks))
        sim.do(self.circuit)
        bad_values = (sim.read_across_shots(self.syndromes) != inputs).any(axis=0)
        if self.scratch:
            bad_values |= sim.read_across_shots(self.scratch).any(axis=0)
        bad_signs = (sim.read_phase_flipped_across_shots() != signs) & ~bad_values
        stats = sim.operation_statistics()
        return int(bad_values.sum()), int(bad_signs.sum()), stats.num_toffoli_like, dict(stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('circuit', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--shots', type=int, default=102400)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--stratified', action='store_true')
    args = parser.parse_args()
    if args.shots < BATCH or args.shots % BATCH or args.workers < 1 or args.report.exists():
        parser.error('Use a positive multiple of 256 shots, positive worker count and a fresh report')
    start = time.monotonic()
    replay = Replay(args.circuit, args.stratified)
    totals = replay.circuit.operation_statistics()
    config = dict(circuit_sha256=sha256(args.circuit), seed=args.seed, expected_shots=args.shots,
                  batch_size=BATCH, stratified=args.stratified, num_ops=len(replay.circuit),
                  max_toffoli_count=totals.num_toffoli_like, qubits=replay.circuit.num_qubits)
    tasks = _batch_tasks(args.shots, BATCH, args.seed)
    checkpoint = args.report.with_suffix('.jsonl')
    with _checkpoint(checkpoint, config, tasks) as (completed, record):
        pending = [task for task in tasks if task[0] not in completed]
        with _batch_results(replay, pending, args.workers) as results:
            for task, result in zip(pending, results):
                record(task, result)
                if len(completed) % 16 == 0:
                    print(f'{len(completed) * BATCH}/{args.shots} shots', flush=True)
        rows = list(completed.values())
    values, signs, toffoli = (sum(row[i] for row in rows) for i in range(3))
    shots = len(rows) * BATCH
    failures = values + signs
    eps = 1.0 if failures == shots else float(betainccinv(failures + 1, shots - failures, 2.0**-128))
    cost = dqi_cost(config['qubits'], toffoli/shots, eps) if not args.stratified and eps < 1/16 else None
    report = dict(**config, shots=shots, value_errors=values, phase_errors=signs,
                  mean_toffoli=toffoli/shots, model_cost=cost,
                  scope='Independent Kickmix replay and paper confidence bound',
                  epsilon_upper=eps if not args.stratified else None, seconds=time.monotonic()-start)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))
    return int(bool(values or signs) if args.stratified else cost is None)


if __name__ == '__main__':
    raise SystemExit(main())
