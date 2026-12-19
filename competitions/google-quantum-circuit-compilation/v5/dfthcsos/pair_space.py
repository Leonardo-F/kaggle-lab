"""Exact shifted two-body operator in the orthonormal symmetric pair basis.

The objective ``error_2`` is the Frobenius norm of
``sum_{rho,c} X_rc (x) X_rc - tei - (S (x) I + I (x) S) / 2``.
We represent symmetric N x N matrices in an orthonormal basis of the
``D = N(N+1)/2 = 2926`` dimensional symmetric matrix space.  In that basis the
two-body operator is a ``D x D`` symmetric matrix.
"""

from __future__ import annotations

from collections.abc import Mapping
import numpy as np


def orthonormal_symmetric_basis(n: int) -> np.ndarray:
    """Return basis matrices ``B[a]`` (D, n, n) orthonormal in Frobenius norm."""
    d = n * (n + 1) // 2
    basis = np.zeros((d, n, n), dtype=np.float64)
    k = 0
    for i in range(n):
        for j in range(i, n):
            if i == j:
                basis[k, i, i] = 1.0
            else:
                v = 1.0 / np.sqrt(2.0)
                basis[k, i, j] = v
                basis[k, j, i] = v
            k += 1
    return basis


def pair_coords(symmetric: np.ndarray) -> np.ndarray:
    """Coordinates of symmetric matrices in the orthonormal symmetric basis.

    ``symmetric`` has shape ``(..., N, N)``.  Diagonal entries are unchanged and
    off-diagonal entries are multiplied by sqrt(2), so the coordinate inner
    product equals the Frobenius inner product.
    """
    arr = np.asarray(symmetric, dtype=np.float64)
    if arr.ndim < 2 or arr.shape[-1] != arr.shape[-2]:
        raise ValueError("expected (..., N, N)")
    n = arr.shape[-1]
    iu, ju = np.triu_indices(n)
    mult = np.where(iu == ju, 1.0, np.sqrt(2.0))
    return (arr[..., iu, ju] * mult).reshape(arr.shape[:-2] + (n * (n + 1) // 2,))


def reconstruct_symmetric(coords: np.ndarray, n: int) -> np.ndarray:
    """Inverse of :func:`pair_coords`."""
    arr = np.asarray(coords, dtype=np.float64)
    iu, ju = np.triu_indices(n)
    mult = np.where(iu == ju, 1.0, np.sqrt(2.0))
    d = n * (n + 1) // 2
    flat = arr.reshape(-1, d)
    mats = np.zeros((flat.shape[0], n, n), dtype=np.float64)
    mats[:, iu, ju] = flat / mult[None, :]
    mats[:, ju, iu] = flat / mult[None, :]
    return mats.reshape(arr.shape[:-1] + (n, n))


def build_pair_target(official):
    """Build ``G = TEI + shift`` and return its eigenvalues/eigenvectors.

    The construction is byte-for-byte the objective of the official verifier's
    ``error_2``: ``tei + 0.5 (S x I + I x S)``.  The fixed shifts are loaded
    from the official package by :mod:`v5.dfthcsos.bridge`.
    """
    n = 76
    tei = np.asarray(official.ref["tei"], dtype=np.float64)
    S = np.asarray(official.S, dtype=np.float64)
    G = tei.copy()
    diag = np.arange(n)
    G[:, :, diag, diag] += 0.5 * S[:, :, None]
    G[diag, diag, :, :] += 0.5 * S[None, :, :]
    basis = orthonormal_symmetric_basis(n)
    bf = basis.reshape(basis.shape[0], n * n)
    gf = G.reshape(n * n, n * n)
    M = (bf @ gf) @ bf.T
    M = 0.5 * (M + M.T)
    ev, V = np.linalg.eigh(M)
    order = np.argsort(ev)[::-1]
    ev = ev[order]
    V = V[:, order]
    norm2 = float(np.sum(ev * ev))
    return {
        "ev": ev,
        "V": V,
        "norm2": norm2,
        "dimension": int(M.shape[0]),
        "pair_matrix": M,
    }


def spectral_tail(ev: np.ndarray, ranks: tuple[int, ...]) -> dict[str, float]:
    """Frobenius tail after truncating to the leading ``K`` pair eigenvectors."""
    ev = np.asarray(ev, dtype=np.float64)
    return {
        str(int(k)): float(np.sqrt(np.sum(ev[k:] ** 2)))
        for k in ranks
        if 0 <= int(k) < len(ev)
    }


def lowest_safe_rank(ev: np.ndarray, target: float = 0.016) -> int | None:
    """Smallest K whose full-tensor Frobenius tail is at or below target."""
    ev = np.asarray(ev, dtype=np.float64)
    tail2 = np.cumsum(ev[::-1] ** 2)[::-1]
    # tail2[k] = sum_{j>=k} ev[j]**2
    ok = np.where(tail2 <= target * target)[0]
    if not len(ok):
        return None
    return int(ok[0])
