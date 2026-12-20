"""Smoke tests for the V5 CLI (build + score); verification needs official data."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from v5 import cli


ROOT = Path(__file__).resolve().parents[2]


class CliTests(unittest.TestCase):
    def test_build_invsqrt_matches_recorded_sha(self):
        receipt = json.loads(
            (ROOT / 'v5/invsqrt/results/invsqrt_v5_64shot.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            info = cli.build_invsqrt(Path(tmp))
            self.assertEqual(info['sha256'], receipt['circuit_sha256'])
            self.assertTrue((Path(tmp) / 'invsqrt.kmb').is_file())
            self.assertEqual(info['qubits'], 89)

    def test_score_command_accepts_defaults(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(['score'])
        self.assertEqual(code, 0)
        report = json.loads(buf.getvalue())
        self.assertTrue(report['gate_passed'])
        self.assertAlmostEqual(report['overall_score'], 7.649034990414156, places=12)

    def test_gate_returns_nonzero_without_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.json'
            bad.write_text('{"status": "FAIL"}')
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(['gate', '--invsqrt', str(bad), '--dqi', str(bad),
                                 '--dfthcsos', str(bad)])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(buf.getvalue())['gate_passed'])


if __name__ == '__main__':
    unittest.main()
