"""Existing pressure loss and randomized restart search."""
import ctypes
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from algorithms.geometry.array import enclosing_box
from algorithms.continuous.contact import separate, optimize
from algorithms.portfolio.windows import layout_side


def pressure_objective(library: Path):
    function = ctypes.CDLL(str(library.resolve())).pressure_loss
    array = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    function.argtypes = (ctypes.c_int, ctypes.c_double, array, array)
    function.restype = ctypes.c_double

    def loss(x, n, side):
        gradient = np.empty_like(x)
        return function(n, side, x, gradient), gradient

    return loss


def search(n, starts, attempts, seed, loss):
    best, side = enclosing_box(starts[0])
    rng = np.random.default_rng(seed)
    for restart in range(attempts):
        pattern = restart % 5
        seed = (best if pattern < 3 else starts[restart % len(starts)]).copy()
        length = layout_side(seed)
        target = max(np.sqrt(n), min(side - .00008, length - .00008) - rng.choice(
            [0., .0005, .002, .006, .012, .025],
        ))
        seed[:, :2] -= (length - target) * .5
        if restart:
            scale = rng.choice([.005, .014, .035, .070, .13])
            seed += scale * rng.normal(size=seed.shape)
            if pattern == 2:
                # Coherently turn a cluster and give the optimizer new contacts.
                center = seed[rng.integers(n), :2]
                near = np.linalg.norm(seed[:, :2] - center, axis=1) < rng.uniform(1.5, 3.5)
                seed[near, 2] += rng.choice([-1, 1]) * rng.uniform(.10, .40)
        result = minimize(
            loss, seed.ravel(), args=(n, target), jac=True, method='L-BFGS-B',
            options={'maxiter': 550, 'ftol': 2e-15, 'gtol': 1e-9},
        )
        if result.fun > .001:
            continue
        poses, repaired_side = separate(result.x.reshape(n, 3).copy())
        if repaired_side < side - 2e-6:
            best, side = poses, repaired_side
    if side < layout_side(starts[0]) - 2e-6:
        _, best, side = optimize((n, best, 4))
    return n, best, side
