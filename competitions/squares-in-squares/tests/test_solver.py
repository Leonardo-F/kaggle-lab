import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algorithms.config import Budget
from algorithms.geometry.layout import validate_layout
from algorithms.native.build import build
from algorithms.solver import run_search, solve
from algorithms.validation.csv_io import read_layouts
from experiments.benchmark import split


class SolverTests(unittest.TestCase):
    def test_independent_does_not_read_archive_and_retains_other_structures(self):
        normal_open = Path.open

        def guarded_open(path, *args, **kwargs):
            self.assertFalse(path.name.endswith('_witnesses.tsv') or 'submissions' in path.parts, path)
            return normal_open(path, *args, **kwargs)

        with patch.object(Path, 'open', guarded_open):
            candidate = solve(5, budget=Budget(families=('templates', 'diagonal-strip')))
        self.assertLess(candidate.side, 3)
        self.assertFalse(validate_layout(candidate.tiles))

    def test_stratified_sets_are_fixed_disjoint_and_cover_each_band(self):
        dev, holdout = split('dev100'), split('holdout100')
        self.assertEqual(len(set(dev) | set(holdout)), 200)
        for sizes in (dev, holdout):
            self.assertEqual([(n-1)//10 for n in sizes], list(range(100)))

    def test_checkpoint_retains_coordinates_and_resumes_exactly(self):
        sizes = (2, 5, 7, 18)
        budget = Budget(families=('templates', 'diagonal-strip'))
        arguments = dict(sizes=sizes, max_n=20, seed=42, budget=budget)
        with TemporaryDirectory() as td:
            checkpoint = Path(td) / 'pass.sqlite'
            _, partial, _ = run_search('independent', **arguments, checkpoint=checkpoint, stop_after=2)
            self.assertEqual(set(partial), {2, 5})
            with sqlite3.connect(checkpoint) as connection:
                record = json.loads(connection.execute('SELECT payload FROM puzzle WHERE n=5').fetchone()[0])
            self.assertGreater(len(record['candidates']), 1)
            self.assertEqual(len(record['candidates'][0]['tiles']), 5)
            _, resumed, _ = run_search('independent', **arguments, checkpoint=checkpoint)
            _, direct, _ = run_search('independent', **arguments)
            self.assertEqual(direct, resumed)
            with self.assertRaisesRegex(ValueError, 'Checkpoint'):
                run_search('independent', **{**arguments, 'seed': 7}, checkpoint=checkpoint)

    def test_cli_separates_refine_and_replay_and_preserves_input(self):
        with TemporaryDirectory() as td:
            source = Path(td) / 'own.csv'
            source.write_text('id,n,square_id,x,y,angle\n0,1,0,0.500000000000000000001,.5,0\n')
            path = Path(td) / 'refined.csv'
            report = Path(td) / 'report.json'
            command = [sys.executable, '-m', 'algorithms.solver']
            completed = subprocess.run(
                [*command, 'refine', '--input', str(source), '--output', str(path),
                 '--report', str(report), '--lp-steps', '1'], cwd=ROOT, capture_output=True, check=True)
            self.assertEqual(json.loads(completed.stdout)['mode'], 'refine')
            self.assertEqual(read_layouts(source), read_layouts(path))
            replay_report = Path(td) / 'replayed.json'
            subprocess.run([*command, 'replay', '--input', str(path), '--report', str(replay_report)],
                           cwd=ROOT, capture_output=True, check=True)
            result = json.loads(replay_report.read_text())
            self.assertEqual(result['mode'], 'replay')
            self.assertTrue(result['valid'])
            blocked = subprocess.run(
                [*command, 'independent', '--input', str(source), '--output', str(path),
                 '--report', str(report)], cwd=ROOT, capture_output=True)
            self.assertNotEqual(blocked.returncode, 0)

    def test_contact_improvement_keeps_seed_metadata_and_is_legal(self):
        with TemporaryDirectory() as td:
            source = Path(td) / 'self-generated.csv'
            source.write_text('id,n,square_id,x,y,angle\n0,3,0,.5,.5,0\n1,3,1,1.57,.5,0\n2,3,2,.5,1.63,0\n')
            _, winners, details = run_search(
                'refine', sizes=(3,), max_n=3, seed=42, input_path=source,
                budget=Budget(families=(), optimizers=('contact',), lp_steps=3))
            winner = winners[3]
            self.assertEqual(winner.method, 'contact')
            self.assertEqual(winner.parameters['seed'], 42 + 1009 * 3)
            self.assertEqual(details[0]['optimization'][0]['status'], 'improved')
            self.assertLess(winner.side, 2.13)
            self.assertFalse(validate_layout(winner.tiles))

    @unittest.skipUnless(shutil.which('g++') and shutil.which('node'), 'C++ and Node toolchains required')
    def test_scanners_and_javascript_families_supply_candidates(self):
        methods = ('tilted-band', 'rotated-core', 'clipped-rows', 'double-band')
        arguments = dict(sizes=(17, 18, 39, 126), max_n=126, seed=42,
                         budget=Budget(families=methods, pool_size=16, borders=False, max_drop=0))
        _, winners, details = run_search('independent', **arguments)
        available = {candidate['method'] for row in details for candidate in row['retained']}
        self.assertTrue({'tilted-strip', 'rectangular-core', 'clipped-rows',
                         'double-band', 'seam-matching'} <= available, available)
        self.assertTrue(all(not validate_layout(candidate.tiles) for candidate in winners.values()))

    @unittest.skipUnless(shutil.which('g++'), 'C++ toolchain required')
    def test_native_experiment_kernels_and_pressure(self):
        with TemporaryDirectory() as td:
            directory = Path(td)
            for name in ('lattice_matching', 'pinwheel_sweep'):
                binary = directory / name
                subprocess.run(['g++', '-O3', '-std=c++20', str(ROOT / 'experiments' / (name + '.cpp')),
                                '-o', str(binary)], check=True)
                result = subprocess.check_output([str(binary), '3'], text=True)
                self.assertTrue(result.strip())
            from algorithms.continuous.pressure import pressure_objective
            import numpy as np
            objective = pressure_objective(build('pressure_loss', directory))
            value, gradient = objective(np.array([.5, .5, 0.]), 1, 1.)
            self.assertAlmostEqual(value, 0)
            self.assertTrue(np.all(gradient == 0))


if __name__ == '__main__':
    unittest.main()
