"""Numerical regression tests for the self-developed DFTHCSOS optimizers."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algorithms.chemistry_research import factorization as f


class TreeTests(unittest.TestCase):
    def test_integer_signs_preserve_projectors_at_quadrant_boundaries(self):
        edges = np.array([[0, 2], [0, 1], [2, 3], [1, 4]])
        words = np.array([
            [0, 8, 8, 0],
            [8, 0, 8, 8],
            [1, 5, 9, 13],
            [14, 15, 4, 12],
        ])
        canonical, error = f.canonicalize_angle_words(words, edges, bits=4)
        self.assertTrue(np.all((0 <= canonical) & (canonical < 8)))
        self.assertLess(error, 1e-14)
        vectors = f.decode_angle_words(words, edges, bits=4)
        canonical_vectors = f.decode_angle_words(canonical, edges, bits=4)
        np.testing.assert_allclose(
            vectors[:, :, None] * vectors[:, None, :],
            canonical_vectors[:, :, None] * canonical_vectors[:, None, :],
            atol=1e-14,
        )
        np.testing.assert_array_equal(
            canonical, [[0, 0, 0, 0], [0, 0, 0, 0], [1, 3, 1, 5], [6, 1, 4, 4]],
        )
        encoded = f.encode_angle_words(canonical_vectors, edges, bits=4)
        np.testing.assert_allclose(
            f.decode_angle_words(encoded, edges, bits=4), canonical_vectors, atol=1e-14,
        )
        np.testing.assert_array_equal(
            f.canonicalize_angle_words(canonical, edges, bits=4)[0], canonical,
        )

    def test_rejects_unprepared_parent_and_out_of_range_word(self):
        with self.assertRaisesRegex(ValueError, 'parent'):
            f.decode_angle_words(np.array([[0, 0]]), [[1, 2], [0, 1]])
        with self.assertRaisesRegex(ValueError, 'outside'):
            f.canonicalize_angle_words(np.array([[8]]), [[0, 1]], bits=3)


class GaugeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('g++'), 'optional native gauge replay requires g++')
    def test_gauge_lowers_lcu_without_changing_augmented_gram(self):
        source = ROOT / 'algorithms/chemistry_research/gauge.cpp'
        rng = np.random.default_rng(1094)
        weights = rng.normal(size=(2, 4, 4))
        identity = rng.normal(size=(2, 4))
        original = np.concatenate((weights, identity[:, None, :]), axis=1)
        with TemporaryDirectory() as directory:
            library = Path(directory) / 'gauge.so'
            subprocess.run(
                ['g++', '-std=c++17', '-O2', '-shared', '-fPIC', str(source), '-o', str(library)],
                check=True,
                capture_output=True,
            )
            result = f.optimize_gauge(weights, identity, library=library, sweeps=2, seed=451)
        revised = np.concatenate((result.weights, result.h2_identity[:, None, :]), axis=1)
        np.testing.assert_allclose(
            original @ original.swapaxes(-1, -2),
            revised @ revised.swapaxes(-1, -2),
            atol=1e-13,
        )
        np.testing.assert_array_equal(original[:, :-1], weights)
        np.testing.assert_array_equal(original[:, -1], identity)
        self.assertEqual(len(result.norm_history), 3)
        self.assertTrue(np.all(np.diff(result.norm_history) <= 0))
        self.assertGreater(result.accepted, 0)
        self.assertLess(result.norm_history[-1], result.norm_history[0])


class RankProjectionTests(unittest.TestCase):
    def test_packed_target_retains_the_full_pair_tensor_norm(self):
        base = np.array([[0.17, -0.4], [-0.4, 0.32]])
        shift = np.array([[0.1, 0.6], [0.6, -0.3]])
        tei = base[:, :, None, None] * base[None, None, :, :]
        eye = np.eye(2)
        target = tei + 0.5 * (
            shift[:, :, None, None] * eye[None, None, :, :]
            + eye[:, :, None, None] * shift[None, None, :, :]
        )
        packed = f.pack_rank_target(tei, shift)
        np.testing.assert_allclose(np.linalg.norm(packed), np.linalg.norm(target), atol=1e-14)

    def test_rank_stage_matches_direct_residual_and_removes_one_channel(self):
        rng = np.random.default_rng(2135)
        vectors = rng.normal(size=(2, 4, 3))
        vectors /= np.linalg.norm(vectors, axis=2)[:, :, None]
        weights = rng.normal(size=(2, 4, 4))
        offsets = rng.normal(size=(2, 4))
        i, j = np.tril_indices(vectors.shape[-1])
        scale = np.where(i == j, 1.0, np.sqrt(2.0))
        projectors = (vectors[..., i] * vectors[..., j] * scale).swapaxes(-1, -2)
        old_channels = projectors @ weights
        original_target = np.einsum('rkc,rlc->kl', old_channels, old_channels)
        stages = list(f.project_rank(vectors, weights, offsets, original_target, target_rank=2))
        self.assertEqual([stage.weights.shape[-1] for stage in stages], [3, 2])
        for stage in stages:
            self.assertEqual(stage.offsets.shape, (2, stage.weights.shape[-1]))
            channels = projectors @ stage.weights
            residual = np.einsum('rkc,rlc->kl', channels, channels) - original_target
            np.testing.assert_allclose(stage.packed_error, np.linalg.norm(residual), atol=1e-12)
            for old, new in zip(old_channels, channels):
                eigenvalues = np.linalg.eigvalsh(old @ old.T - new @ new.T)
                self.assertGreaterEqual(eigenvalues[0], -1e-12)
                self.assertLess(abs(eigenvalues[-2]), 1e-12)
            old_channels = channels


class IdentityOffsetTests(unittest.TestCase):
    def setUp(self):
        self.vectors = np.array([[[1.0, 0.0], [0.0, 1.0]]])
        self.weights = np.array([[[1.0, 0.3], [0.4, -0.9]]])
        self.offsets = np.array([[0.35, -0.42]])
        self.h0 = np.array([[-0.7, 0.19], [0.19, 1.3]])
        self.gap_constant = 0.3

    def test_analytic_spectral_gradient_matches_central_difference(self):
        model = f.IdentityOffsetModel(
            self.vectors, self.weights, self.h0, self.gap_constant,
        )
        _, gradient = model.value_gradient(self.offsets, smoothing=0.01)
        for index in range(self.offsets.size):
            plus = self.offsets.copy()
            minus = self.offsets.copy()
            plus.flat[index] += 1e-5
            minus.flat[index] -= 1e-5
            upper, _ = model.value_gradient(plus, smoothing=0.01)
            lower, _ = model.value_gradient(minus, smoothing=0.01)
            self.assertAlmostEqual(gradient.flat[index], (upper - lower) / 2e-5, places=10)

    def test_smooth_offset_stage_improves_physical_objective(self):
        result = f.optimize_identity_offsets(
            self.vectors, self.weights, self.offsets, self.h0, self.gap_constant,
            smoothing=1e-3, maxiter=8,
        )
        self.assertLess(result.final.lambda_eff, result.initial.lambda_eff)
        self.assertGreater(result.final.gap, 0)
        self.assertEqual(result.offsets.shape, self.offsets.shape)
        expected = self.h0 - np.diag((self.weights[0] @ result.offsets[0]))
        values, rows = result.final.eigenvalues, result.final.eigenvectors
        np.testing.assert_allclose(expected @ rows, rows * values, atol=1e-13)
        np.testing.assert_array_equal(self.offsets, [[0.35, -0.42]])


if __name__ == '__main__':
    unittest.main()
