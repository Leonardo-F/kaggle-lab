"""Audit the stored DFTHCSOS data without changing a factorization."""

from collections.abc import Sequence
import importlib
from pathlib import Path
import sys

import numpy as np

from algorithms.chemistry_research.factorization import decode_angle_words
from algorithms.submission import ARRAY_KEYS, fingerprint


def official_module(data_root: Path, name: str):
    verifiers = (data_root / "verifiers").resolve()
    source = verifiers.joinpath(*name.split(".")).with_suffix(".py")
    if not source.is_file():
        raise FileNotFoundError(f"Missing official module: {source}")
    sys.path.insert(0, str(verifiers))
    try:
        module = importlib.import_module(name)
        if Path(module.__file__).resolve() != source:
            raise ValueError(f"{name} was already loaded from a different data root")
        return module
    finally:
        sys.path.remove(str(verifiers))


def _checkpoint(path: Path, bits: int, extra: Sequence[str] = ()):
    if not 2 <= bits <= 32:
        raise ValueError("Angle precision must be between 2 and 32 bits")
    keys = ("angle_words", "tree_edges", *extra)
    archive = np.load(path, allow_pickle=False)
    if not isinstance(archive, np.lib.npyio.NpzFile):
        raise ValueError("Expected a NumPy NPZ angle checkpoint")
    with archive:
        if missing := set(keys).difference(archive.files):
            raise ValueError(f"Missing checkpoint fields: {', '.join(sorted(missing))}")
        arrays = {key: archive[key] for key in keys}
    words, edges = arrays["angle_words"], arrays["tree_edges"]
    if words.ndim != 2 or not words.size:
        raise ValueError("Expected a nonempty table of integer angle words")
    vectors = decode_angle_words(words, edges, bits=bits)
    return words.astype(np.int64, copy=False), edges, arrays, vectors


def _dead_mask(words: np.ndarray, edges: np.ndarray, bits: int) -> np.ndarray:
    """Track exact zero amplitudes on a validated, outward-ordered tree."""
    half_period = 1 << (bits - 1)
    zero = np.ones((len(words), len(edges) + 1), dtype=bool)
    zero[:, 0] = False
    dead = np.empty_like(words, dtype=bool)
    for column, (parent, child) in enumerate(edges):
        dead[:, column] = zero[:, parent]
        angle = words[:, column] % half_period
        zero[:, child] = zero[:, parent] | (angle == 0)
        zero[:, parent] |= angle == half_period // 2
    return dead


def structure(checkpoint: Path, bits: int) -> dict:
    """Summarize quantized vectors and weights using the stored words."""
    words, edges, arrays, vectors = _checkpoint(checkpoint, bits, ("W",))
    weights = arrays["W"]
    if weights.ndim != 3 or not weights.size or not np.isfinite(weights).all():
        raise ValueError("Expected finite rank-by-basis-by-channel weights")
    orbitals = len(edges) + 1
    ranks, bases, channels = weights.shape
    if len(words) != orbitals + ranks * bases:
        raise ValueError("Angle rows must cover the orbital rows and every rank/basis pair")
    dead = _dead_mask(words, edges, bits)
    support = (np.abs(vectors[orbitals:]) > 1e-12).sum(axis=1)
    singular_values = np.linalg.svd(weights, compute_uv=False)
    weight_ranks = (singular_values > 1e-8 * singular_values[:, :1]).sum(axis=1)
    depth = np.zeros(orbitals, dtype=int)
    for parent, child in edges:
        depth[child] = depth[parent] + 1
    return {
        "status": "stored-angle-table-audit",
        "checkpoint_sha256": fingerprint(checkpoint),
        "bits": bits,
        "ranks": ranks,
        "basis_vectors_per_rank": bases,
        "channels_per_rank": channels,
        "addresses": len(words),
        "words": words.size,
        "dead_words": int(dead.sum()),
        "dead_nonzero": int(np.count_nonzero(words[dead])),
        "exact_zero_weight_fraction": float((weights == 0).mean()),
        "near_zero_weight_fraction": float((np.abs(weights) < 1e-8).mean()),
        "median_vector_support": float(np.median(support)),
        "mean_vector_support": float(support.mean()),
        "min_support": int(support.min()),
        "max_support": int(support.max()),
        "channels": ranks * channels,
        "weight_ranks": weight_ranks.tolist(),
        "median_weight_rank": float(np.median(weight_ranks)),
        "tree_depth_max": int(depth.max()),
        "mean_group_weight_norm": float(np.linalg.norm(weights.reshape(ranks, -1), axis=1).mean()),
        "max_vector_unit_norm_error": float(np.max(np.abs(np.linalg.norm(vectors, axis=1) - 1))),
        "unique_word_rows": len(np.unique(words, axis=0)),
    }


def precision(data_root: Path, checkpoint: Path, source_bits: int, precisions: Sequence[int]) -> dict:
    """Evaluate nearest-even rounding while keeping the submitted weights fixed."""
    bits = tuple(precisions)
    if not bits or len(bits) != len(set(bits)) or any(not 2 <= n <= source_bits for n in bits):
        raise ValueError("Choose distinct precisions between 2 and the source precision")
    keys = sorted(ARRAY_KEYS - {"tree_edges"})
    words, edges, arrays, _ = _checkpoint(checkpoint, source_bits, keys)
    verifier = official_module(data_root, "dfthcsos.verify")
    inputs = verifier.load_inputs({key: arrays[key] for key in keys})
    report = []
    for width in bits:
        rounded = np.rint(words / (1 << (source_bits - width))).astype(np.int64) % (1 << width)
        metrics = verifier.evaluate_words(inputs, rounded, edges, width)
        report.append({
            "bits": width,
            "dead_words": int(_dead_mask(rounded, edges, width).sum()),
            "error_1_mHa": float(1000 * metrics["error_1"]),
            "error_2_mHa": float(1000 * metrics["error_2"]),
            "lambda_eff": float(metrics["lambda_eff"]),
            "passes_accuracy": bool(verifier.passes_accuracy(metrics)),
        })
    return {
        "status": "official-math-only",
        "checkpoint_sha256": fingerprint(checkpoint),
        "verifier_sha256": fingerprint(Path(verifier.__file__)),
        "source_bits": source_bits,
        "results": report,
    }


_TILE_ROWS, _LOW_COLUMNS, _TILES, _BATCH_WORDS = 1024, 16, 4, 3


def _columns(values: np.ndarray, bit: int) -> list[int]:
    table = ((values >> bit) & 1).reshape(-1, _LOW_COLUMNS)
    return [int.from_bytes(column.tobytes(), "little")
            for column in np.packbits(table.T, axis=1, bitorder="little")]


def _paired_rank(columns: list[int]) -> int:
    pivots = {}
    for column in columns:
        while column:
            bit = column.bit_length() - 1
            if bit not in pivots:
                pivots[bit] = column
                break
            column ^= pivots[bit]
    return (len(pivots) + 1) // 2


def _proxy(deltas: np.ndarray, bits: int) -> int:
    return sum(_paired_rank(_columns(tile, bit))
               for batch in deltas for slot in batch.T
               for tile in slot.reshape(_TILES, _TILE_ROWS) for bit in range(bits))


def dead_angles(checkpoint: Path, bits: int = 11) -> dict:
    """Count changes in the V3.7 rank proxy after strict single-bit improvements."""
    words, edges, _, _ = _checkpoint(checkpoint, bits)
    if words.shape[1] % _BATCH_WORDS or len(words) > _TILES * _TILE_ROWS:
        raise ValueError("Expected three-word batches and at most 4096 addresses")
    dead = _dead_mask(words, edges, bits)
    batches = words.reshape(len(words), -1, _BATCH_WORDS).transpose(1, 0, 2)
    deltas = np.pad(batches, ((0, 0), (0, _TILES * _TILE_ROWS - len(words)), (0, 0)))
    deltas[1:] ^= deltas[:-1].copy()
    baseline = _proxy(deltas, bits)
    accepted, neutral = 0, 0
    for address, word in np.argwhere(dead):
        batch, slot = divmod(word, _BATCH_WORDS)
        tile, offset = divmod(address, _TILE_ROWS)
        high, low = divmod(offset, _LOW_COLUMNS)
        adjacent = deltas[batch:batch + 2, tile * _TILE_ROWS:(tile + 1) * _TILE_ROWS, slot]
        for bit in range(bits):
            change = 0
            for table in adjacent:
                columns = _columns(table, bit)
                old = _paired_rank(columns)
                columns[low] ^= 1 << int(high)
                change += _paired_rank(columns) - old
            if change < 0:
                deltas[batch:batch + 2, address, slot] ^= 1 << bit
                accepted += 1
            elif change == 0:
                neutral += 1
    return {
        "status": "v3.7-compiler-rank-proxy",
        "checkpoint_sha256": fingerprint(checkpoint),
        "total_words": words.size,
        "dead_words": int(dead.sum()),
        "dead_nonzero": int(np.count_nonzero(words[dead])),
        "tested_bit_flips": int(dead.sum()) * bits,
        "baseline_bilinear_products": baseline,
        "optimized_bilinear_products": _proxy(deltas, bits),
        "accepted_bit_flips": accepted,
        "neutral_bit_flips": neutral,
    }
