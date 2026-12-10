"""Numerical optimizers for the V3 DFTHCSOS research lineage.

The inputs are caller-owned arrays. The archived checkpoints can be used for
loader builds without repeating these optimizations.
"""

from collections.abc import Iterator
import ctypes
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import minimize


def _tree_edges(tree_edges, edge_count):
    edges = np.asarray(tree_edges)
    if edges.shape != (edge_count, 2) or edges.dtype.kind not in 'iu':
        raise ValueError('Expected one integer parent-child pair per angle')
    seen = {0}
    for parent, child in edges:
        if int(parent) not in seen:
            raise ValueError('Each parent must be prepared before its child')
        if int(child) in seen or not 0 <= child <= edge_count:
            raise ValueError('Each child must be a new orbital in the tree')
        seen.add(int(child))
    return edges


def _half_turn(bits):
    if not 1 <= bits <= 52:
        raise ValueError('Angle precision must be between 1 and 52 bits')
    return 1 << (bits - 1)


def _angle_table(words, tree_edges, bits):
    words = np.asarray(words)
    if words.ndim != 2 or words.dtype.kind not in 'iu' or len(words) == 0:
        raise ValueError('Expected a nonempty 2D table of integer angle words')
    half = _half_turn(bits)
    if np.any(words < 0) or np.any(words >= 2 * half):
        raise ValueError('An angle word is outside the precision range')
    return words.astype(np.int64, copy=False), _tree_edges(tree_edges, words.shape[1]), half


def _decode_words(words, edges, half):
    vectors = np.zeros((len(words), len(edges) + 1))
    vectors[:, 0] = 1.0
    for step, (parent, child) in enumerate(edges):
        # In an outward-ordered tree this child is still at zero amplitude.
        theta = np.pi * (words[:, step] / half)
        amplitude = vectors[:, parent].copy()
        vectors[:, parent] = amplitude * np.cos(theta)
        vectors[:, child] = amplitude * np.sin(theta)
    return vectors


def decode_angle_words(words, tree_edges, *, bits=11) -> np.ndarray:
    """Apply the ordered tree with fixed-point angle words to the root orbital."""
    return _decode_words(*_angle_table(words, tree_edges, bits))


def encode_angle_words(vectors, tree_edges, *, bits=11) -> np.ndarray:
    """Collapse tree edges in reverse and round the angles to fixed-point words."""
    amplitudes = np.array(vectors, dtype=np.float64, copy=True)
    if (amplitudes.ndim != 2 or not amplitudes.size or not np.isfinite(amplitudes).all()
            or np.any(~np.any(amplitudes != 0, axis=1))):
        raise ValueError('Expected finite, nonzero orbital vectors in each row')
    edges = _tree_edges(tree_edges, amplitudes.shape[1] - 1)
    half = _half_turn(bits)
    words = np.zeros((len(amplitudes), len(edges)), dtype=np.int64)
    for step in range(len(edges) - 1, -1, -1):
        parent, child = edges[step]
        x, y = amplitudes[:, parent], amplitudes[:, child]
        words[:, step] = np.rint(np.arctan2(y, x) / np.pi * half).astype(np.int64) % (2 * half)
        amplitudes[:, parent] = np.hypot(x, y)
        amplitudes[:, child] = 0
    return words


def canonicalize_angle_words(words, tree_edges, *, bits=11) -> tuple[np.ndarray, float]:
    """Move every angle into the nonnegative-sine half turn, up to row signs."""
    source, edges, half = _angle_table(words, tree_edges, bits)
    canonical = source.copy()
    signs = np.ones((len(source), len(edges) + 1), dtype=np.int8)
    for step in range(len(edges) - 1, -1, -1):
        parent, child = edges[step]
        angle = source[:, step]
        parent_sign, child_sign = signs[:, parent], signs[:, child]
        zero_sine = (angle == 0) | (angle == half)
        sine_sign = np.where(angle < half, 1, -1)
        incoming = np.where(zero_sine, parent_sign * sine_sign, child_sign * sine_sign)
        cosine_sign, outgoing_sine = parent_sign * incoming, child_sign * incoming
        canonical[:, step] = np.where(
            cosine_sign == outgoing_sine,
            angle + np.where(cosine_sign == 1, 0, half),
            np.where(cosine_sign == 1, -angle, half - angle),
        ) % (2 * half)
        signs[:, parent] = incoming
    u, v = _decode_words(source, edges, half), _decode_words(canonical, edges, half)
    error = float(np.max(np.minimum(np.linalg.norm(u - v, axis=1), np.linalg.norm(u + v, axis=1))))
    if np.any(canonical >= half) or error >= 1e-12:
        raise RuntimeError('Angle sign canonicalization failed to preserve the projectors')
    return canonical, error


@dataclass(frozen=True)
class GaugeResult:
    weights: np.ndarray
    h2_identity: np.ndarray
    norm_history: np.ndarray
    accepted: int
    gram_max_abs_error: float


def optimize_gauge(weights, h2_identity, *, library: Path, sweeps: int, seed: int) -> GaugeResult:
    """Apply the shared V3.3/V3.6 native gauge to submitted W and H2_I."""
    weights = np.asarray(weights, dtype=np.float64)
    h2_identity = np.asarray(h2_identity, dtype=np.float64)
    if (weights.ndim != 3 or not weights.size
            or h2_identity.shape != (weights.shape[0], weights.shape[2])
            or not np.isfinite(weights).all() or not np.isfinite(h2_identity).all()):
        raise ValueError('Expected finite weights (R, B, C) and identity coefficients (R, C)')
    if sweeps < 0 or not 0 <= seed < 1 << 64:
        raise ValueError('Invalid gauge sweep count or seed')
    original = np.ascontiguousarray(np.concatenate((weights, h2_identity[:, None, :]), axis=1))
    rotated = original.copy()
    history = np.empty(sweeps + 1, dtype=np.float64)
    native = ctypes.CDLL(str(Path(library).resolve())).optimize_channel_gauge
    contiguous = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    native.argtypes = [contiguous, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, ctypes.c_uint64, contiguous]
    native.restype = ctypes.c_int
    accepted = native(rotated, *rotated.shape, sweeps, seed, history)
    before = original @ original.swapaxes(-1, -2)
    after = rotated @ rotated.swapaxes(-1, -2)
    error = float(np.max(np.abs(after - before)))
    if not np.allclose(after, before, rtol=1e-12, atol=1e-10):
        raise RuntimeError('The channel gauge failed to preserve the augmented Gram matrix')
    return GaugeResult(rotated[:, :-1], rotated[:, -1], history, accepted, error)


def _pair_layout(orbitals):
    i, j = np.tril_indices(orbitals)
    return i, j, np.where(i == j, 1.0, np.sqrt(2.0))


def pack_rank_target(two_body_integrals, shift) -> np.ndarray:
    """Return the packed ERI plus symmetry-shift target for rank projection."""
    shift = np.asarray(shift, dtype=np.float64)
    integrals = np.asarray(two_body_integrals)
    orbitals = len(shift)
    if shift.shape != (orbitals, orbitals) or integrals.shape != (orbitals,) * 4:
        raise ValueError('Inconsistent orbital dimensions in rank projection target')
    i, j, scale = _pair_layout(orbitals)
    identity, packed_shift = (i == j).astype(float), shift[i, j] * scale
    target = integrals[i[:, None], j[:, None], i[None, :], j[None, :]]
    target = target * scale[:, None] * scale[None, :]
    target += 0.5 * (packed_shift[:, None] * identity[None, :] +
                     identity[:, None] * packed_shift[None, :])
    return target


def shifted_one_body_base(one_body_integrals, two_body_integrals, shift, *, electrons, beta_1):
    """Form the one-body matrix before subtracting channel identity offsets."""
    orbitals = np.shape(one_body_integrals)[0]
    return (one_body_integrals - 0.5 * np.einsum('prrq->pq', two_body_integrals)
            - 0.5 * electrons * shift + beta_1 * np.eye(orbitals))


def _factors(vectors, weights):
    vectors = np.asarray(vectors, dtype=np.float64)
    weights = np.asarray(weights, dtype=np.float64)
    if (vectors.ndim != 3 or weights.ndim != 3 or not vectors.size or not weights.size
            or vectors.shape[:2] != weights.shape[:2]
            or not np.isfinite(vectors).all() or not np.isfinite(weights).all()):
        raise ValueError('Expected matching finite factor arrays (R, B, N) and (R, B, C)')
    return vectors, weights


def _packed_projectors(vectors):
    i, j, scale = _pair_layout(vectors.shape[-1])
    return (vectors[..., i] * vectors[..., j] * scale).swapaxes(-1, -2)


def _channel_weight(w, offsets):
    return np.sum((abs(w).sum(axis=0) + abs(offsets + w.sum(axis=0))) ** 2)


def _choose_projection(channels, weights, offsets, residual):
    gram = channels.T @ channels
    coupling = channels.T @ (residual @ channels)
    _, vectors = np.linalg.eigh(gram)
    directions = [*vectors[:, :5].T]
    offset_gram = np.outer(offsets, offsets)
    for penalty in (0.01, 0.1, 1.0, 10.0):
        _, vectors = np.linalg.eigh(gram + penalty * offset_gram)
        directions.extend(vectors[:, :2].T)

    dimension = len(offsets)
    indices = np.arange(dimension)
    identity = np.eye(dimension)
    previous = _channel_weight(weights, offsets)
    best_value = float('inf')
    for direction in directions:
        pivot = int(np.argmax(abs(direction)))
        direction = direction * np.sign(direction[pivot])
        reflection = direction.copy()
        reflection[pivot] -= 1
        norm = reflection @ reflection
        householder = identity if norm < 1e-24 else identity - 2 * np.outer(reflection, reflection) / norm
        transform = householder[:, indices != pivot]
        w, o = weights @ transform, offsets @ transform
        residual_change = (direction @ gram @ direction)**2 - 2 * direction @ coupling @ direction
        lcu_change = _channel_weight(w, o) - previous
        value = residual_change + max(lcu_change, 0) * 1e-8 + 1e-6 * (offsets @ direction)**2
        if value < best_value:
            best_value = value
            best = w, o, transform, direction, lcu_change

    w, o, transform, direction, lcu_change = best
    removed = channels @ direction
    residual -= np.outer(removed, removed)
    return w, o, channels @ transform, lcu_change


@dataclass(frozen=True)
class RankStage:
    weights: np.ndarray
    offsets: np.ndarray
    packed_error: float
    lcu_delta: float


def project_rank(vectors, weights, offsets, target_packed, *, target_rank: int) -> Iterator[RankStage]:
    """Yield V3.6 Householder stages using centered offsets H2_I - sum_B(W)."""
    vectors, weights = _factors(vectors, weights)
    offsets = np.asarray(offsets, dtype=np.float64)
    if offsets.shape != (weights.shape[0], weights.shape[-1]) or not np.isfinite(offsets).all():
        raise ValueError('Expected finite centered offsets of shape (R, C)')
    if not 1 <= target_rank <= weights.shape[-1]:
        raise ValueError('Target rank is outside the source channel count')
    orbitals = vectors.shape[-1]
    pair_count = orbitals * (orbitals + 1) // 2
    target = np.asarray(target_packed)
    if target.shape != (pair_count, pair_count) or not np.isfinite(target).all():
        raise ValueError('Invalid packed two-body target')
    channels = _packed_projectors(vectors) @ weights
    flattened = channels.transpose(1, 0, 2).reshape(pair_count, -1)
    residual = flattened @ flattened.T - target
    for _ in range(weights.shape[-1] - target_rank):
        projected = [
            _choose_projection(x, w, o, residual)
            for x, w, o in zip(channels, weights, offsets)
        ]
        w, o, x, delta = zip(*projected)
        weights, offsets, channels = np.array(w), np.array(o), np.array(x)
        yield RankStage(weights.copy(), offsets.copy(), float(np.linalg.norm(residual)), float(sum(delta)))


@dataclass(frozen=True)
class OffsetEvaluation:
    lambda_total: float
    gap: float
    lambda_eff: float
    eigenvalues: np.ndarray
    eigenvectors: np.ndarray


class IdentityOffsetModel:
    """Fixed two-body Gram and one-body spectrum as functions of centered offsets."""

    def __init__(self, vectors, weights, one_body_base, gap_constant):
        vectors, weights = _factors(vectors, weights)
        self.orbitals = vectors.shape[-1]
        base = np.asarray(one_body_base, dtype=np.float64)
        if (base.shape != (self.orbitals, self.orbitals) or not np.isfinite(base).all()
                or not np.allclose(base, base.T) or not np.isfinite(gap_constant)):
            raise ValueError('Expected a finite symmetric one-body base and gap constant')
        self.i, self.j, self.scale = _pair_layout(self.orbitals)
        self.base = base[self.i, self.j] * self.scale
        self.channels = (_packed_projectors(vectors) @ weights).transpose(1, 0, 2)
        self.channels = self.channels.reshape(len(self.i), -1).copy()
        self.trace_channels = (self.i == self.j).astype(float) @ self.channels
        self.l1 = np.abs(weights).sum(axis=1).ravel()
        self.sums = weights.sum(axis=1).ravel()
        self.offset_shape = weights.shape[::2]
        self.gap_constant = float(gap_constant)

    def _offsets(self, values):
        values = np.asarray(values, dtype=np.float64)
        if values.shape != self.offset_shape or not np.isfinite(values).all():
            raise ValueError('Expected finite centered offsets of shape (R, C)')
        return values.ravel()

    def _hamiltonian(self, flat_offsets):
        lower = (self.base - self.channels @ flat_offsets) / self.scale
        hamiltonian = np.empty((self.orbitals, self.orbitals))
        hamiltonian[self.i, self.j] = lower
        hamiltonian[self.j, self.i] = lower
        return hamiltonian

    def hamiltonian(self, offsets) -> np.ndarray:
        """Reconstruct the one-body matrix at the supplied centered offsets."""
        return self._hamiltonian(self._offsets(offsets))

    def _evaluate(self, offsets, smoothing, *, gradient):
        flat = self._offsets(offsets)
        if not 0 < smoothing < float('inf'):
            raise ValueError('Smoothing must be finite and positive')
        eigenvalues, eigenvectors = np.linalg.eigh(self._hamiltonian(flat))
        eigen_abs = np.sqrt(eigenvalues**2 + smoothing**2)
        coeff = flat + self.sums
        coeff_abs = np.sqrt(coeff**2 + smoothing**2)
        lambda_total = eigen_abs.sum() + 0.25 * np.sum((self.l1 + coeff_abs)**2)
        gap = self.gap_constant + eigen_abs.sum() - eigenvalues.sum() + 0.5 * (flat @ flat)
        squared = gap * (2 * lambda_total - gap)
        if not gradient:
            lambda_eff = float(np.sqrt(squared)) if 0 < gap <= 2 * lambda_total else float('nan')
            return OffsetEvaluation(float(lambda_total), float(gap), lambda_eff, eigenvalues, eigenvectors)

        spectral = (eigenvectors * (eigenvalues / eigen_abs)) @ eigenvectors.T
        derivative = -self.channels.T @ (spectral[self.i, self.j] * self.scale)
        lambda_grad = derivative + 0.5 * (self.l1 + coeff_abs) * coeff / coeff_abs
        gap_grad = derivative + self.trace_channels + flat
        result = (2 * gap * lambda_grad + 2 * (lambda_total - gap) * gap_grad) / 2500
        return float(squared / 2500), result.reshape(self.offset_shape)

    def value_gradient(self, offsets, *, smoothing: float) -> tuple[float, np.ndarray]:
        """Return the scaled squared amplification and its analytic gradient."""
        return self._evaluate(offsets, smoothing, gradient=True)

    def evaluate(self, offsets) -> OffsetEvaluation:
        """Evaluate the archive's near-unsmoothed physical objective."""
        return self._evaluate(offsets, 1e-12, gradient=False)


@dataclass(frozen=True)
class OffsetResult:
    offsets: np.ndarray
    initial: OffsetEvaluation
    final: OffsetEvaluation
    iterations: int
    converged: bool


def optimize_identity_offsets(vectors, weights, offsets, one_body_base, gap_constant, *,
                              smoothing=1e-3, maxiter=70) -> OffsetResult:
    """Replay the selected V3.7 smoothing stage at fixed two-body factors."""
    model = IdentityOffsetModel(vectors, weights, one_body_base, gap_constant)
    initial = model.evaluate(offsets)
    source = np.asarray(offsets, dtype=np.float64)

    def objective(flat):
        value, gradient = model.value_gradient(flat.reshape(source.shape), smoothing=smoothing)
        return value, gradient.ravel()

    result = minimize(
        objective, source.ravel().copy(), jac=True, method='L-BFGS-B',
        options={'maxiter': maxiter, 'ftol': 1e-12, 'gtol': 1e-8, 'maxcor': 15},
    )
    optimized = result.x.reshape(source.shape)
    return OffsetResult(
        optimized, initial, model.evaluate(optimized), int(result.nit), bool(result.success),
    )
