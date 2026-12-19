"""Block-dictionary parameterization and Adam fit for the E1 numerical probe.

Parameters
----------
U     : R x B x N raw vectors; each row is normalized before use.
w     : R x B x C weights.
X_rc  = sum_b w[r,b,c] u[r,b] u[r,b]^T.
G_hat = sum_{r,c} X_rc (x) X_rc.

The optimizer targets the top ``K0`` eigencomponents of the shifted pair
operator.  Gradients are analytic and checked against finite differences by
``gradient_check``.
"""

from __future__ import annotations

from dataclasses import dataclass
import time

import numpy as np

from .pair_space import pair_coords


@dataclass
class FitResult:
    raw_u: np.ndarray
    w: np.ndarray
    history: list[dict]
    initial_error2: float
    final_error2: float
    final_loss: float
    steps: int
    seconds: float


def _tri(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    iu, ju = np.triu_indices(n)
    mult = np.where(iu == ju, 1.0, np.sqrt(2.0))
    return iu, ju, mult


def atom_coords(unit_vectors: np.ndarray, iu: np.ndarray, ju: np.ndarray, mult: np.ndarray) -> np.ndarray:
    """Map unit vectors u (..., N) to coordinates of u u^T in the pair basis."""
    u = np.asarray(unit_vectors, dtype=np.float64)
    return u[..., iu] * u[..., ju] * mult


def normalized(raw_u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    nrm = np.linalg.norm(raw_u, axis=2, keepdims=True)
    return raw_u / nrm, nrm


def dictionary_forward(
    raw_u: np.ndarray,
    w: np.ndarray,
    ev: np.ndarray,
    V: np.ndarray,
    k0: int,
) -> dict:
    """Compute X, loss and intermediates for the top-``k0`` target G0."""
    r, b, _ = raw_u.shape
    c = w.shape[2]
    iu, ju, mult = _tri(raw_u.shape[2])
    u, nrm = normalized(raw_u)
    atoms = atom_coords(u, iu, ju, mult)  # R, B, D
    x3 = np.einsum("rbd,rbc->rdc", atoms, w)  # R, D, C
    x = x3.transpose(1, 0, 2).reshape(atoms.shape[2], r * c)
    vk = V[:, :k0]
    y = vk.T @ x
    gram = x.T @ x
    const = float(np.sum(ev[:k0] ** 2))
    loss = const - 2.0 * float(np.sum(ev[:k0, None] * y * y)) + float(np.sum(gram * gram))
    return {
        "u": u,
        "norm": nrm,
        "atoms": atoms,
        "x3": x3,
        "x": x,
        "y": y,
        "gram": gram,
        "loss": loss,
        "iu": iu,
        "ju": ju,
        "mult": mult,
    }


def gradient(
    raw_u: np.ndarray,
    w: np.ndarray,
    ev: np.ndarray,
    V: np.ndarray,
    k0: int,
) -> tuple[float, np.ndarray, np.ndarray, dict]:
    """Return loss, dL/dw, dL/draw_u and forward intermediates."""
    r, b, n = raw_u.shape
    c = w.shape[2]
    fwd = dictionary_forward(raw_u, w, ev, V, k0)
    x = fwd["x"]
    x3 = fwd["x3"]
    atoms = fwd["atoms"]
    y = fwd["y"]
    gram = fwd["gram"]
    dx = (-4.0 * (V[:, :k0] @ (ev[:k0, None] * y)) + 4.0 * (x @ gram))
    dx3 = dx.reshape(x.shape[0], r, c).transpose(1, 0, 2)
    grad_w = np.einsum("rbd,rdc->rbc", atoms, dx3)
    grad_atoms = np.einsum("rdc,rbc->rbd", dx3, w)  # R, B, D
    iu, ju, mult = fwd["iu"], fwd["ju"], fwd["mult"]
    grad_u = np.empty_like(fwd["u"])
    for rr in range(r):
        coef = grad_atoms[rr] / mult[None, :]  # B, D
        gmat = np.zeros((b, n, n), dtype=np.float64)
        gmat[:, iu, ju] = coef
        gmat[:, ju, iu] = coef
        grad_u[rr] = 2.0 * np.einsum("bij,bj->bi", gmat, fwd["u"][rr])
    u = fwd["u"]
    grad_raw = (grad_u - u * np.sum(u * grad_u, axis=2, keepdims=True)) / fwd["norm"]
    return fwd["loss"], grad_w, grad_raw, fwd


def true_error2(raw_u: np.ndarray, w: np.ndarray, ev: np.ndarray, V: np.ndarray) -> float:
    """Frobenius error against the full shifted two-body target."""
    r, b, n = raw_u.shape
    c = w.shape[2]
    iu, ju, mult = _tri(n)
    u, _ = normalized(raw_u)
    atoms = atom_coords(u, iu, ju, mult)
    x3 = np.einsum("rbd,rbc->rdc", atoms, w)
    x = x3.transpose(1, 0, 2).reshape(atoms.shape[2], r * c)
    y = V.T @ x
    gram = x.T @ x
    value = float(np.sum(ev * ev) - 2.0 * np.sum(ev[:, None] * y * y) + np.sum(gram * gram))
    return float(np.sqrt(max(0.0, value)))


def gradient_check(seed: int = 0) -> dict:
    """Small synthetic finite-difference check of both analytic gradients."""
    rng = np.random.default_rng(seed)
    n, r, b, c, d, k0 = 4, 1, 3, 2, 10, 10
    iu, ju, _ = _tri(n)
    raw = rng.normal(size=(r, b, n))
    raw /= np.linalg.norm(raw, axis=2, keepdims=True)
    w = rng.normal(size=(r, b, c)) * 0.1
    g0 = rng.normal(size=(d, d))
    ev, V = np.linalg.eigh((g0 + g0.T) / 2.0)
    loss, gw, gr, _ = gradient(raw, w, ev, V, k0)
    eps = 1e-6
    iw = np.unravel_index(int(np.argmax(np.abs(gw))), gw.shape)
    ww = w.copy()
    ww[iw] += eps
    lp = gradient(raw, ww, ev, V, k0)[0]
    ww[iw] -= 2 * eps
    lm = gradient(raw, ww, ev, V, k0)[0]
    fd_w = (lp - lm) / (2.0 * eps)
    iu_ = np.unravel_index(int(np.argmax(np.abs(gr))), gr.shape)
    rr = raw.copy()
    rr[iu_] += eps
    lp = gradient(rr, w, ev, V, k0)[0]
    rr[iu_] -= 2 * eps
    lm = gradient(rr, w, ev, V, k0)[0]
    fd_r = (lp - lm) / (2.0 * eps)
    return {
        "loss": float(loss),
        "w_index": [int(x) for x in iw],
        "w_analytic": float(gw[iw]),
        "w_finite_difference": float(fd_w),
        "raw_index": [int(x) for x in iu_],
        "raw_analytic": float(gr[iu_]),
        "raw_finite_difference": float(fd_r),
        "ok": bool(np.isclose(gw[iw], fd_w, rtol=1e-5, atol=1e-7)
                   and np.isclose(gr[iu_], fd_r, rtol=1e-5, atol=1e-7)),
    }


def run_adam(
    ev: np.ndarray,
    V: np.ndarray,
    *,
    rank_r: int = 9,
    bases_b: int = 146,
    ensemble_c: int = 45,
    k0: int = 405,
    steps: int = 600,
    seed: int = 0,
    lr: float = 0.01,
    w_scale: float = 0.01,
    log_every: int = 10,
    raw_init: np.ndarray | None = None,
    w_init: np.ndarray | None = None,
    on_log=None,
) -> FitResult:
    """Run the E1 first-order block-dictionary fit; deterministic given seed."""
    t0 = time.time()
    rng = np.random.default_rng(seed)
    if raw_init is None:
        raw_u = rng.normal(size=(rank_r, bases_b, 76))
        raw_u /= np.linalg.norm(raw_u, axis=2, keepdims=True)
    else:
        raw_u = np.array(raw_init, dtype=np.float64, copy=True)
    if w_init is None:
        w = rng.normal(size=(rank_r, bases_b, ensemble_c)) * w_scale
    else:
        w = np.array(w_init, dtype=np.float64, copy=True)
    if raw_u.shape != (rank_r, bases_b, 76) or w.shape != (rank_r, bases_b, ensemble_c):
        raise ValueError("initial array shape mismatch")

    m_raw = np.zeros_like(raw_u)
    v_raw = np.zeros_like(raw_u)
    m_w = np.zeros_like(w)
    v_w = np.zeros_like(w)
    b1, b2, eps = 0.9, 0.999, 1e-8
    history: list[dict] = []
    initial = None
    loss = float("nan")
    for it in range(1, steps + 1):
        loss, gw, gr, _ = gradient(raw_u, w, ev, V, k0)
        if it == 1:
            initial = true_error2(raw_u, w, ev, V)
            history.append({"step": 1, "loss": float(loss), "error2": initial})
            if on_log:
                on_log(history[-1])
        elif it % log_every == 0:
            err = true_error2(raw_u, w, ev, V)
            entry = {"step": it, "loss": float(loss), "error2": err}
            history.append(entry)
            if on_log:
                on_log(entry)
        m_raw = b1 * m_raw + (1 - b1) * gr
        v_raw = b2 * v_raw + (1 - b2) * gr * gr
        m_w = b1 * m_w + (1 - b1) * gw
        v_w = b2 * v_w + (1 - b2) * gw * gw
        bc1 = 1.0 - b1 ** it
        bc2 = 1.0 - b2 ** it
        raw_u -= lr * (m_raw / bc1) / (np.sqrt(v_raw / bc2) + eps)
        w -= lr * (m_w / bc1) / (np.sqrt(v_w / bc2) + eps)

    final_err = true_error2(raw_u, w, ev, V)
    entry = {"step": steps, "loss": float(loss), "error2": final_err, "phase": "after_update"}
    history.append(entry)
    if on_log:
        on_log(entry)
    return FitResult(
        raw_u=raw_u,
        w=w,
        history=history,
        initial_error2=float(initial if initial is not None else final_err),
        final_error2=float(final_err),
        final_loss=float(loss),
        steps=steps,
        seconds=float(time.time() - t0),
    )
