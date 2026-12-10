"""Exercise explicit profiles and local scoring from qcc's normal entry."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import qcc


class ResearchWorkflowTests(unittest.TestCase):
    def test_research_profile_requires_checkpoint_without_overwriting_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / 'candidate'
            with self.assertRaisesRegex(ValueError, 'requires --chemistry-angles'):
                qcc.build(out, 'dfthcsos', None, None, profile='v37')
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, 'Pilot profile'):
                qcc.build(out, 'all', None, root / 'pilot.zip', profile='v37')
            self.assertFalse(out.exists())

    def test_reused_circuits_must_match_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'invsqrt.kmb').write_bytes(b'not the Pilot')
            with self.assertRaisesRegex(ValueError, 'Pilot'):
                qcc.build(root / 'candidate', 'invsqrt', None, None,
                          profile='v37', reuse_pilot=root)
            self.assertFalse((root / 'candidate').exists())

    def test_cli_score_requires_distinct_verified_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = []
            for key, value in qcc.baseline()['local']['costs'].items():
                file = root / f'{key}.json'
                file.write_text(json.dumps({
                    'status': 'local-task-verifiers-passed',
                    'official_circuit_verified': True,
                    'kaggle_scored': False, 'scope': [key], 'salt': '',
                    'files': {key + '.kmb': 'a' * 64},
                    'verifiers': {key + '/verify.py': 'b' * 64},
                    'results': {key: {'status': 'PASS', 'score': value, 'verified_shots': 1}},
                }))
                files.append(file)
            captured = io.StringIO()
            with patch.object(sys, 'argv', ['qcc.py', 'score', '--report', *map(str, files)]):
                with contextlib.redirect_stdout(captured):
                    self.assertEqual(qcc.main(), 0)
            self.assertAlmostEqual(json.loads(captured.getvalue())['score'], 5.810299063, places=8)
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                qcc.score([*files, files[0]])
            with self.assertRaisesRegex(ValueError, 'task names'):
                qcc.score(files[:2])

    def test_static_resources_reports_gate_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'invsqrt.kmx').write_text('CCX q0 q1 q2\n')
            record = qcc.submission.check(root, ('invsqrt',), resources=True)
            self.assertEqual(record['circuits']['invsqrt.kmx']['toffoli_like'], 1)
            self.assertEqual(record['circuits']['invsqrt.kmx']['qubits'], 3)


if __name__ == '__main__':
    unittest.main()
