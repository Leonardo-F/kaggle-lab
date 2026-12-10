"""Benchmark integrity and numerical audit tests using synthetic inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algorithms.cost_model import overall_score
from algorithms.submission import ARRAY_KEYS, pilot_manifest
from benchmarking import chemistry, cli, public
from benchmarking.spectrum import residual_bound


class PublicBenchmarkTests(unittest.TestCase):
    def setUp(self):
        local = TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.root = Path(local.name)
        source = self.root / "submission"
        reports = {}
        members = {}
        for task, names in public.MEMBERS.items():
            for name in names:
                path = source / name
                path.parent.mkdir(exist_ok=True, parents=True)
                data = name.encode("utf-8")
                path.write_bytes(data)
                members[name] = hashlib.sha256(data).hexdigest()
            reports[task] = {"score": 10.0 + len(task), "status": "PASS",
                             "verified_shots": public.SHOTS[task]}
            if task == "dfthcsos":
                reports[task]["submission_sha256"] = "f" * 64
            else:
                reports[task]["circuit_sha256"] = members[f"{task}.kmb"]
        costs = {key: result["score"] for key, result in reports.items()}
        total = overall_score(pilot_manifest()["local"]["reference_costs"], costs)
        self.receipt = self.root / "receipt.txt"
        raw = json.dumps({"members": members, "verify": reports, "gm": total}).encode("utf-8")
        self.receipt.write_bytes(raw)
        self.source, self.reports = source, reports
        self.digest = hashlib.sha256(raw).hexdigest()

    def check(self):
        with patch.object(public, "AUTHOR_RECEIPT_SHA256", self.digest):
            return public.check_reference(self.source, self.receipt)

    def test_hash_gate_distinguishes_author_receipt_from_checked_files(self):
        reference = self.check()
        self.assertEqual(reference["member_count"], 18)
        self.assertEqual(reference["status"], "reference-hashes-matched")
        self.assertEqual(reference["historical_author_receipt"]["sha256"], self.digest)
        (self.source / "dfthcsos" / "angle_k_13.kmb").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "angle_k_13"):
            self.check()
        self.receipt.write_bytes(self.receipt.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Author receipt SHA-256"):
            self.check()

    def test_compares_full_budgets_and_distinguishes_segmented_dqi(self):
        reference = self.check()
        original = {
            "status": "public-reference-official-verifiers-passed", "salt": "",
            "results": {key: self.reports[key] for key in public.SCRIPTS},
        }
        dqi = {"status": "PASS_SEGMENTED", "results": {"dqi": {**self.reports["dqi"], "salt": ""}}}
        self.assertIsNone(public.compare_results(reference, [original])["local_total"])
        combined = public.compare_results(reference, [dqi, original])
        self.assertAlmostEqual(combined["local_total"], combined["author_receipt_local_total"])
        self.assertEqual(combined["task_results"]["dqi"]["evidence"], "segmented-replay")
        self.assertEqual(combined["author_kaggle_public_total"], "33.62285")
        dqi["results"]["dqi"]["verified_shots"] //= 2
        with self.assertRaisesRegex(ValueError, "default budget"):
            public.compare_results(reference, [dqi])
        dqi["results"]["dqi"].update(self.reports["dqi"], salt="alternate")
        with self.assertRaisesRegex(ValueError, "default salt"):
            public.compare_results(reference, [dqi])

    def test_verification_routes_the_original_directory_cli(self):
        kit = self.root / "official"
        script = kit / "verifiers" / public.SCRIPTS["dfthcsos"]
        script.parent.mkdir(parents=True)
        script.write_text("# fixture\n", encoding="utf-8")
        completed = SimpleNamespace(returncode=0, stdout="simulator progress\n" +
                                    json.dumps(self.reports["dfthcsos"]))
        with patch.object(public, "AUTHOR_RECEIPT_SHA256", self.digest), \
                patch.object(public.subprocess, "run", return_value=completed) as invoke:
            run = public.verify_reference(kit, self.source, self.receipt, "dfthcsos")
        command = invoke.call_args.args[0]
        self.assertEqual(command[-2:], [str(script), str(self.source / "dfthcsos")])
        self.assertEqual(run["results"]["dfthcsos"]["verified_shots"], 78_016)
        self.assertEqual(len(run["files"]), 16)


class ChemistryBenchmarkTests(unittest.TestCase):
    def setUp(self):
        local = TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.root = Path(local.name)
        self.checkpoint = self.root / "candidate.npz"
        self.edges = np.array([[0, 1], [1, 2], [0, 3]])

    def test_dead_angles_use_exact_zero_propagation_and_strict_proxy_gain(self):
        words = np.array([[0, 3, 1], [16, 3, 4]])
        dead = chemistry._dead_mask(words, self.edges, 6)
        np.testing.assert_array_equal(dead, [[False, True, False], [False, False, True]])
        np.savez(self.checkpoint, angle_words=words[:1], tree_edges=self.edges)
        audit = chemistry.dead_angles(self.checkpoint, 6)
        self.assertEqual(audit["tested_bit_flips"], 6)
        self.assertEqual(audit["accepted_bit_flips"], 2)
        self.assertEqual((audit["baseline_bilinear_products"], audit["optimized_bilinear_products"]), (3, 1))

    def test_structure_cli_checks_tree_and_reports_quantized_support(self):
        word = np.array([[0, 3, 1]])
        np.savez(self.checkpoint, angle_words=np.repeat(word, 5, axis=0),
                 tree_edges=self.edges, W=np.ones((1, 1, 1)))
        parser = argparse.ArgumentParser()
        cli.add_arguments(parser)
        args = parser.parse_args(["structure", "--bits", "6", "--checkpoint", str(self.checkpoint)])
        report = cli.run(args)
        self.assertEqual(report["addresses"], 5)
        self.assertEqual(report["dead_words"], 5)
        self.assertEqual(report["median_vector_support"], 2)
        self.assertEqual(report["tree_depth_max"], 2)
        np.savez(self.checkpoint, angle_words=word, tree_edges=self.edges[::-1])
        with self.assertRaisesRegex(ValueError, "parent"):
            chemistry.dead_angles(self.checkpoint, 6)

    def test_precision_preserves_weights_and_rounds_ties_to_even_with_wrap(self):
        fields = {key: np.ones(1) for key in ARRAY_KEYS - {"tree_edges"}}
        np.savez(self.checkpoint, angle_words=np.array([[0, 3, 63]]),
                 tree_edges=self.edges, **fields)
        official = self.root / "verify.py"
        official.touch()

        def evaluate_words(inputs, words, edges, width):
            np.testing.assert_array_equal(inputs["W"], [1])
            np.testing.assert_array_equal(words, [[0, 2, 0]])
            np.testing.assert_array_equal(edges, self.edges)
            self.assertEqual(width, 5)
            return {"error_1": 0.002, "error_2": 0.012, "lambda_eff": 4.0}

        fixture = SimpleNamespace(__file__=official, load_inputs=lambda arrays: arrays,
                                  evaluate_words=evaluate_words, passes_accuracy=lambda metrics: True)
        with patch.object(chemistry, "official_module", return_value=fixture):
            report = chemistry.precision(self.root, self.checkpoint, 6, [5])
        self.assertEqual(report["status"], "official-math-only")
        self.assertEqual(report["results"][0]["error_2_mHa"], 12)

    def test_psd_rank_bound_keeps_negative_spectrum_in_residual(self):
        values = np.array([2.0, -0.5, 3.0, 1.0])
        report = residual_bound(values, threshold=1.12)
        self.assertEqual(report["minimum_unconstrained_psd_rank"], 2)
        self.assertEqual(report["negative_eigenvalue_count"], 1)
        self.assertAlmostEqual(report["rank_vs_optimal_residual_mHa"]["2"], 1000 * np.sqrt(1.25))
        self.assertIsNone(residual_bound(values, threshold=0.4)["minimum_unconstrained_psd_rank"])


if __name__ == "__main__":
    unittest.main()
