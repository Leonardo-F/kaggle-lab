"""V5 DFTHCSOS E1 numerical prototype (spectral block dictionary, no circuits).

Examples (from the competition directory, with V5_OFFICIAL_ROOT set)::

    python -B -m v5.dfthcsos.e1 spectral --out /tmp/e1_spectral.json
    python -B -m v5.dfthcsos.e1 fit --steps 600 --out /tmp/e1_ckpt.npz
    python -B -m v5.dfthcsos.e1 evaluate --checkpoint /tmp/e1_ckpt.npz \
        --out v5/dfthcsos/results/e1_results.json \
        --candidate-out v5/dfthcsos/results/e1_candidate.npz

``fit`` measures the continuous (unquantized) error_2.  ``evaluate`` uses the
unmodified official metric functions on the resulting arrays; the W/H2_I choice
there is a diagnostic ridge construction, not an optimized candidate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

from v5.spec import DFTHCSOS

from .bridge import load_official, load_sample_inputs, threshold_summary
from .dictionary import FitResult, gradient_check, run_adam, true_error2
from .pair_space import (
    build_pair_target,
    lowest_safe_rank,
    pair_coords,
    reconstruct_symmetric,
    spectral_tail,
)
from .projection import plain_qrom_projection, reference_qrom_measure

# Official reference sample's 12-bit lambda_eff (SCORING_README worked example).
REFERENCE_SAMPLE_LAMBDA_EFF = 49.30136925057438


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load_target_cached(official, cache: str | None):
    if cache and Path(cache).is_file():
        z = np.load(cache)
        return z["ev"], z["V"]
    t0 = time.time()
    target = build_pair_target(official)
    ev, V = target["ev"], target["V"]
    if cache:
        np.savez(cache, ev=ev, V=V)
    print(f"target built in {time.time()-t0:.1f}s (D={len(ev)})", flush=True)
    return ev, V


def _target_summary(ev: np.ndarray) -> dict:
    ranks = (254, 290, 300, 320, 350, 405)
    return {
        "dimension": int(len(ev)),
        "norm2": float(np.sum(ev * ev)),
        "top_eigenvalues": [float(x) for x in ev[:8]],
        "largest_negative_eigenvalue": float(ev[-1]),
        "tails": spectral_tail(ev, ranks),
        "lowest_safe_rank_tail_0.016": lowest_safe_rank(ev, 0.016),
        "lowest_safe_rank_tail_0.020": lowest_safe_rank(ev, 0.020),
        "interpretation": (
            "Frobenius tail of the shifted pair operator after K leading eigenpairs; "
            "necessary rank bound for R*C and R*B, not sufficient for block feasibility."
        ),
    }


def cmd_spectral(args) -> int:
    official = load_official()
    ev, V = _load_target_cached(official, args.cache)
    summary = _target_summary(ev)
    summary["official_verifier_hashes"] = official.verifier_hashes
    summary["thresholds"] = threshold_summary(official)
    text = json.dumps(summary, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def cmd_fit(args) -> int:
    official = load_official()
    ev, V = _load_target_cached(official, args.cache)
    print(f"start dictionary fit: R={args.rank} B={args.bases} C={args.copies} "
          f"K0={args.k0} steps={args.steps} seed={args.seed}", flush=True)

    def on_log(entry):
        print(f"step {entry['step']:4d} loss {entry['loss']:.6g} "
              f"error2 {entry['error2']:.6g}", flush=True)

    result: FitResult = run_adam(
        ev, V,
        rank_r=args.rank, bases_b=args.bases, ensemble_c=args.copies,
        k0=args.k0, steps=args.steps, seed=args.seed, lr=args.lr,
        w_scale=args.w_scale, log_every=args.log_every,
        raw_init=None, w_init=None, on_log=on_log,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "rank_R": args.rank, "bases_B": args.bases, "copies_C": args.copies,
        "k0": args.k0, "steps": args.steps, "seed": args.seed,
        "learning_rate": args.lr, "w_scale": args.w_scale,
        "initial_error2": result.initial_error2,
        "final_error2": result.final_error2,
        "final_loss": result.final_loss,
        "seconds": result.seconds,
        "history": result.history,
    }
    np.savez(out, raw_u=result.raw_u, w=result.w,
             metadata_json=np.array(json.dumps(meta)))
    log_path = out.with_suffix(".json")
    log_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"saved {out} and {log_path}; final error2={result.final_error2:.6g}", flush=True)
    return 0


def _load_candidate(path: Path) -> tuple[np.ndarray, np.ndarray, dict]:
    z = np.load(path, allow_pickle=False)
    keys = set(z.files)
    if "raw_u" in keys:
        raw = z["raw_u"]
        w = z["w"]
    elif "raw" in keys:  # compatibility with the exploratory /tmp checkpoint
        raw = z["raw"]
        w = z["w"]
    else:
        raise ValueError(f"no raw_u/raw in {path}; keys={sorted(keys)}")
    meta = {}
    if "metadata_json" in keys:
        try:
            meta = json.loads(str(z["metadata_json"]))
        except json.JSONDecodeError:
            meta = {}
    return np.asarray(raw, dtype=np.float64), np.asarray(w, dtype=np.float64), meta


def _candidate_X(raw_u: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return X matrices and their pair coordinates/design matrix."""
    r, b, n = raw_u.shape
    c = w.shape[2]
    u = raw_u / np.linalg.norm(raw_u, axis=2, keepdims=True)
    iu, ju = np.triu_indices(n)
    mult = np.where(iu == ju, 1.0, np.sqrt(2.0))
    atoms = u[:, :, iu] * u[:, :, ju] * mult[None, None, :]
    x3 = np.einsum("rbd,rbc->rdc", atoms, w)
    xcoords = x3.transpose(1, 0, 2).reshape(x3.shape[1], r * c)  # D, K
    xmat = reconstruct_symmetric(xcoords.T, n).reshape(r, c, n, n)
    return xmat, xcoords, x3


def _diagnostic_W(official, xcoords: np.ndarray, xmat: np.ndarray,
                  alpha: float) -> tuple[np.ndarray, dict]:
    """Ridge fit of W_upper so H1' stays near the sample's H1' basis spectrum.

    This is a *diagnostic* for E1 metric evaluation, not a resource-optimal W.
    It uses only the official released sample arrays as a target spectrum.
    """
    sample = load_sample_inputs(official)
    dfm = official.dfthc_math
    n = DFTHCSOS["N"]
    x0 = dfm.reconstruct_x(sample.params["U"], sample.w)
    x0 = np.tril(x0) + np.swapaxes(np.tril(x0, -1), -1, -2)
    h1p0 = dfm.build_h1_prime(
        official.ref["h1_thc"], official.S, official.beta_1,
        official.ref["electrons"], sample.W, x0,
    )
    base = (official.ref["h1_thc"]
            - 0.5 * official.ref["electrons"] * official.S
            + official.beta_1 * np.eye(n))
    target = pair_coords(base - h1p0)  # D
    design = np.asarray(xcoords, dtype=np.float64)  # D, K
    gram = design.T @ design + alpha * np.eye(design.shape[1])
    wvec = np.linalg.solve(gram, design.T @ target)
    W = wvec.reshape(-1)
    # reshape by caller via metadata shape; keep flat vector plus fit residual
    residual = float(np.linalg.norm(design @ wvec - target))
    return W, {"alpha": alpha, "residual_fro": residual,
               "W_norm": float(np.linalg.norm(W))}


def _gates(metrics: dict, resources: dict, thresholds: dict) -> dict:
    return {
        "error_1_le_0.018": bool(metrics["error_1"] <= 0.018),
        "error_2_le_0.018": bool(metrics["error_2"] <= 0.018),
        "Lambda_gt_49.1": bool(metrics["Lambda"] > 49.1),
        "E_gap_gt_3.92": bool(metrics["E_gap"] > 3.92),
        "cost_le_1.4e9": bool(resources["cost"] <= 1.4e9),
        "cost_le_1.2e9": bool(resources["cost"] <= 1.2e9),
    }


def cmd_evaluate(args) -> int:
    official = load_official()
    ev, V = _load_target_cached(official, args.cache)
    raw_u, w, fit_meta = _load_candidate(Path(args.checkpoint))
    r, b, n = raw_u.shape
    c = w.shape[2]
    xmat, xcoords, _ = _candidate_X(raw_u, w)
    err2 = true_error2(raw_u, w, ev, V)

    Wflat, wmeta = _diagnostic_W(official, xcoords, xmat, args.w_alpha)
    W = Wflat.reshape(r, c)
    h1p = official.dfthc_math.build_h1_prime(
        official.ref["h1_thc"], official.S, official.beta_1,
        official.ref["electrons"], W, xmat,
    )
    # One-body vectors diagonalize the submitted H1'.  This makes error_1 zero
    # up to floating-point roundoff; it is not a separate fitted object.
    eigs, vecs = np.linalg.eigh(h1p)
    one_body = vecs.T
    u_all = np.concatenate([one_body, raw_u.reshape(r * b, n)], axis=0)
    metrics = official.dfthc_math.evaluate_dfthc_vectors(
        u_all, w, W, official.S, official.beta_1,
        official.ref, energy_upper=official.energy_upper,
    )
    # Confirm the independently computed block error agrees with official.
    metrics["error_2_pair_space_check"] = float(err2)
    metrics["error_2_pair_space_diff"] = float(abs(err2 - float(metrics["error_2"])))
    metrics = {k: (bool(v) if isinstance(v, (bool, np.bool_)) else float(v))
               for k, v in metrics.items()}

    thresholds = threshold_summary(official)
    shape = {"rank_R": int(r), "bases_B": int(b), "copies_C": int(c),
             "brot_beta": 8, "batch_size_J": 5}
    # J=5 is the task's planned shape; include the J=13 option discovered by
    # exact QROAM/128-qubit screening.  Projections are not circuit receipts.
    projections = {}
    for j in (5, 13):
        ref_proj = plain_qrom_projection(
            official, rank_r=r, bases_b=b, ensemble_c=c,
            beta=8, batch_size=j, lambda_eff=REFERENCE_SAMPLE_LAMBDA_EFF,
        )
        cand_proj = plain_qrom_projection(
            official, rank_r=r, bases_b=b, ensemble_c=c,
            beta=8, batch_size=j,
            lambda_eff=float(metrics["lambda_eff"]),
        )
        projections[f"J{j}"] = {"at_reference_lambda": ref_proj,
                                  "at_measured_candidate_lambda": cand_proj}
    qrom_check = None
    if args.measure_qrom:
        qrom_check = {
            "J5": reference_qrom_measure(official, addresses=76 + r * b, beta=8,
                                          batch_size=5, seed=0),
            "J13": reference_qrom_measure(official, addresses=76 + r * b, beta=8,
                                           batch_size=13, seed=0),
        }

    main_proj = projections["J5"]["at_measured_candidate_lambda"]
    g = _gates(metrics, main_proj, thresholds)
    gates = {
        **g,
        "continuous_error2_le_0.016": bool(metrics["error_2"] <= 0.016),
        "continuous_error2_le_0.018": bool(metrics["error_2"] <= 0.018),
        "all_continuous_main_gates": bool(
            g["error_1_le_0.018"] and g["error_2_le_0.018"]
            and g["Lambda_gt_49.1"] and g["E_gap_gt_3.92"]
            and g["cost_le_1.2e9"]
        ),
    }
    status = "FAIL_E1_CONTINUOUS_GATE" if not gates["all_continuous_main_gates"] else "PASS_CONTINUOUS_GATE"
    result = {
        "schema": "v5.dfthcsos.e1.v1",
        "status": status,
        "measured_vs_projected": {
            "measured": ["spectral eigen-decomposition", "continuous error_2 fit",
                         "official evaluate_dfthc_vectors metrics on continuous candidate"],
            "projected": ["ordinary-QROM T/Q/cost", "no circuit built", "no 64-shot verifier run",
                          "no angle quantization performed"],
        },
        "official_verifier_hashes": official.verifier_hashes,
        "thresholds": thresholds,
        "inputs": {
            "fcidump": str(official.reference.PACKAGED_FCIDUMP),
            "fixed_shifts": str(official.reference.PACKAGED_FIXED_SHIFTS),
            "sample_arrays_used_for": ["diagnostic W ridge target", "baseline context only"],
        },
        "spectral": _target_summary(ev),
        "shape": shape,
        "optimizer": {
            "config": fit_meta,
            "final_error2": float(err2),
            "steps_planned": 600,
        },
        "candidate": {
            "checkpoint": str(Path(args.checkpoint)),
            "sha256": _sha256(Path(args.checkpoint)),
            "W_ridge": wmeta,
        },
        "continuous_metrics_official": metrics,
        "gates": gates,
        "resources": projections,
        "qrom_width_check": qrom_check,
        "conclusion": (
            "E1 numerical fit is far from the continuous gate: error_2 remains "
            f"{float(metrics['error_2']):.3f} (need <=0.016 to quantize), and the "
            f"diagnostic W gives Lambda={float(metrics['Lambda']):.1f} with "
            f"lambda_eff={float(metrics['lambda_eff']):.2f}.  This is a negative "
            "result for error2-only Adam at R9/B146/C45 after 600 steps; it is "
            "not a passing E1 candidate and no circuit was built."
        ),
        "next_steps": [
            "Do not quantize or build circuits from this checkpoint.",
            "Add Lambda/|W| regularization to the joint objective (error_2-only fit drives w/L1 and W too large).",
            "Try joint H1/energy-aware objective and/or multi-start block-ALS rather than longer error_2-only Adam.",
            "Re-screen (R,B,C,beta,J) with J near the 128-qubit cap; J=13 changes the cost projection materially.",
        ],
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.candidate_out:
        cpath = Path(args.candidate_out)
        cpath.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            cpath,
            raw_u=raw_u, w=w, W_upper=W,
            metadata_json=np.array(json.dumps({
                "shape": shape, "W_alpha": args.w_alpha,
                "source_checkpoint": str(Path(args.checkpoint)),
            })),
        )
        result["candidate"]["saved_arrays"] = str(cpath)
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": status,
        "error_1": metrics["error_1"], "error_2": metrics["error_2"],
        "Lambda": metrics["Lambda"], "E_gap": metrics["E_gap"],
        "lambda_eff": metrics["lambda_eff"],
        "J5_projected_cost_at_measured_lambda": main_proj["cost"],
        "gates": gates,
    }, indent=2))
    return 0


def cmd_gradcheck(args) -> int:
    print(json.dumps(gradient_check(args.seed), indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("spectral", help="build G and verify its low-rank tails")
    p.add_argument("--cache", default="/tmp/v5-e1-target.npz")
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_spectral)

    p = sub.add_parser("fit", help="run the continuous block-dictionary Adam fit")
    p.add_argument("--cache", default="/tmp/v5-e1-target.npz")
    p.add_argument("--rank", type=int, default=9)
    p.add_argument("--bases", type=int, default=146)
    p.add_argument("--copies", type=int, default=45)
    p.add_argument("--k0", type=int, default=405)
    p.add_argument("--steps", type=int, default=600)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--lr", type=float, default=0.01)
    p.add_argument("--w-scale", type=float, default=0.01)
    p.add_argument("--log-every", type=int, default=10)
    p.add_argument("--out", default="/tmp/v5-e1-ckpt.npz")
    p.set_defaults(func=cmd_fit)

    p = sub.add_parser("evaluate", help="official metrics, gates, resource projection")
    p.add_argument("--cache", default="/tmp/v5-e1-target.npz")
    p.add_argument("--checkpoint", default="/tmp/v5-e1-ckpt.npz")
    p.add_argument("--w-alpha", type=float, default=0.01)
    p.add_argument("--measure-qrom", action="store_true")
    p.add_argument("--out", default="v5/dfthcsos/results/e1_results.json")
    p.add_argument("--candidate-out", default="v5/dfthcsos/results/e1_candidate.npz")
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("gradcheck", help="finite-difference check of analytic gradients")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_gradcheck)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
