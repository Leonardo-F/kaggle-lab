"""Exercise the CLI against small, independently generated fixtures."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import kickmix as km
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algorithms import submission


class PilotWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'entry'
        self.angles = self.source / 'dfthcsos'
        self.angles.mkdir(parents=True)
        (self.source / 'invsqrt.kmx').write_text('X q0\n')
        km.Circuit('CX q0 q1\n').to_file(str(self.source / 'dqi.kmb'), format='kmb')
        km.Circuit('CCX q0 q1 q2\n').to_file(str(self.angles / 'angle_k_0.kmb'), format='kmb')
        np.savez(self.angles / 'submission.npz',
                 **{key: np.array([1]) for key in submission.ARRAY_KEYS})

    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'qcc.py'), *map(str, args)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr + result.stdout)
        return json.loads(result.stdout) if ok else result.stderr

    def test_pack_roundtrip_and_reproducibility(self):
        first, second = self.root / 'first.zip', self.root / 'second.zip'
        packed = self.run_cli('pack', '--submission', self.source, '--output', first)
        checked = self.run_cli('check', '--submission', self.source, '--sdk')
        archive_checked = self.run_cli('check', '--submission', first, '--sdk')
        self.assertEqual(set(packed['members']), {
            'dqi.kmb', 'invsqrt.kmx', 'dfthcsos/angle_k_0.kmb', 'dfthcsos/submission.npz',
        })
        self.assertEqual(packed['members'], checked['members'])
        self.assertEqual(archive_checked['circuits'], checked['circuits'])
        self.assertEqual(checked['circuits']['dqi.kmb'], {'operations': 1, 'qubits': 2})
        with zipfile.ZipFile(first) as archive:
            self.assertIsNone(archive.testzip())
        self.run_cli('pack', '--submission', self.source, '--output', second)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_pack_preserves_existing_output_and_rejects_nonpilot(self):
        target = self.root / 'existing.zip'
        target.write_bytes(b'keep')
        self.run_cli('pack', '--submission', self.source, '--output', target, ok=False)
        self.assertEqual(target.read_bytes(), b'keep')
        target = self.root / 'must-not-exist.zip'
        error = self.run_cli('pack', '--submission', self.source, '--pilot', '--output', target, ok=False)
        self.assertIn('Pilot', error)
        self.assertFalse(target.exists())

    def test_check_rejects_unexpected_and_duplicate_members(self):
        clean = self.root / 'entry.zip'
        self.run_cli('pack', '--submission', self.source, '--output', clean)
        with zipfile.ZipFile(clean, 'a') as archive:
            archive.writestr('../outside.txt', 'unexpected')
        error = self.run_cli('check', '--submission', clean, ok=False)
        self.assertIn('unexpected', error.lower())
        self.assertFalse((self.root / 'outside.txt').exists())
        duplicate = self.root / 'duplicate.zip'
        self.run_cli('pack', '--submission', self.source, '--output', duplicate)
        with zipfile.ZipFile(duplicate, 'a') as archive:
            archive.writestr('invsqrt.kmb', b'duplicate format')
        error = self.run_cli('check', '--submission', duplicate, ok=False)
        self.assertIn('exactly one', error)

    def test_rejects_gap_and_wrong_factorization(self):
        entry = self.angles / 'angle_k_0.kmb'
        entry.rename(self.angles / 'angle_k_1.kmb')
        self.assertIn('continuous', self.run_cli('check', '--submission', self.source, ok=False))
        (self.angles / 'angle_k_1.kmb').rename(entry)
        np.savez(self.angles / 'submission.npz', unrelated=np.array([1]))
        self.assertIn('six', self.run_cli('check', '--submission', self.source, ok=False))

    def test_baseline_separates_reported_score_and_local_prediction(self):
        report = self.run_cli('baseline')
        self.assertEqual(report['versions'], {'invsqrt': 'V2.10', 'dqi': 'V2.7', 'dfthcsos': 'V2.8'})
        self.assertEqual(report['kaggle']['total'], '5.78100')
        self.assertIsNone(report['kaggle']['task_scores'])
        self.assertEqual(f"{report['local']['predicted_total']:.6f}", '5.810299')
        self.assertEqual(len(report['members']), 18)

    def test_verification_routes_all_tasks_and_rejects_an_official_fail(self):
        verifiers = self.root / 'official' / 'verifiers'
        chemistry = '''def verify(circuits, arrays, tree, salt):
    assert len(circuits) == 1 and circuits[0].num_qubits == 3
    assert set(arrays) == {"U", "W", "H2_I", "H1_I", "Hsym_lower"}
    assert tree[0] == 1 and salt == "fixture"
    return {"status": "PASS", "score": 30}
'''
        invsqrt = '''class ProblemSpecInvSqrt:
    @staticmethod
    def for_n_p(n):
        return n

def verify(circuit, spec, salt):
    assert spec == 10 and circuit.num_qubits == 1 and salt == "fixture"
    return {"status": "PASS", "score": 10}
'''
        dqi = '''class ProblemSpecDQI:
    @staticmethod
    def benchmark_instance():
        return "benchmark"

def verify(circuit, spec, salt):
    assert spec == "benchmark" and circuit.num_qubits == 2 and salt == "fixture"
    return {"status": "PASS", "score": 20}
'''
        for task, script in (('invsqrt', invsqrt), ('dqi', dqi), ('dfthcsos', chemistry)):
            package = verifiers / task
            package.mkdir(parents=True)
            (package / '__init__.py').touch()
            name = 'verify' if task == 'dfthcsos' else f'verify_submission_{task}'
            (package / f'{name}.py').write_text(script)
        receipt = self.root / 'verify.json'
        args = ('verify', '--data-root', verifiers.parent, '--submission', self.source,
                '--report', receipt, '--salt', 'fixture')
        report = self.run_cli(*args)
        details = json.loads(receipt.read_text())
        self.assertEqual(report['status'], 'local-task-verifiers-passed')
        self.assertTrue(details['official_circuit_verified'])
        self.assertFalse(details['kaggle_scored'])
        self.assertEqual([details['results'][key]['score'] for key in submission.TASKS], [10, 20, 30])
        self.assertEqual(details['files']['invsqrt.kmx'],
                         hashlib.sha256((self.source / 'invsqrt.kmx').read_bytes()).hexdigest())

        failing = verifiers / 'dqi' / 'verify_submission_dqi.py'
        failing.write_text(dqi.replace('"status": "PASS", ', ''))
        self.run_cli(*args)
        self.assertTrue(json.loads(receipt.read_text())['official_circuit_verified'])

        failing.write_text(dqi.replace('"PASS"', '"FAIL"'))
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'qcc.py'), *map(str, args)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        details = json.loads(receipt.read_text())
        self.assertFalse(details['official_circuit_verified'])
        self.assertIn('dqi', details['error'])


    def test_verification_supports_the_chemistry_directory_api(self):
        verifiers = self.root / 'official' / 'verifiers'
        package = verifiers / 'dfthcsos'
        package.mkdir(parents=True)
        (package / '__init__.py').touch()
        (package / 'verify.py').write_text('''def verify(directory, *, shots_per_address):
    assert directory.name == 'dfthcsos'
    assert (directory / 'angle_k_0.kmb').is_file()
    assert (directory / 'submission.npz').is_file()
    assert shots_per_address == 64
    return {'status': 'PASS', 'score': 30, 'verified_shots': shots_per_address}
''')
        receipt = self.root / 'chemistry.json'
        args = ('verify', '--task', 'dfthcsos', '--data-root', verifiers.parent,
                '--submission', self.source, '--report', receipt)
        self.run_cli(*args)
        report = json.loads(receipt.read_text())
        self.assertEqual(report['scope'], ['dfthcsos'])
        self.assertEqual(report['results']['dfthcsos']['verified_shots'], 64)
        result = subprocess.run(
            [sys.executable, '-B', str(ROOT / 'qcc.py'), *map(str, args), '--salt', 'unsupported'],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        report = json.loads(receipt.read_text())
        self.assertFalse(report['official_circuit_verified'])
        self.assertIn('does not support --salt', report['error'])


if __name__ == '__main__':
    unittest.main()
