"""S2 direction A — ``diamond_staircase(7, 7)`` near-miss models (n=131).

The construction is the one ``algorithms.constructive.templates.diamond_staircase(7, 7)``
would build if its guard were not present: a 7x7 grid of 45-degree rotated tiles
(49 tiles) plus four triangular corner staircases (4 * 21 = 84 axis-aligned
unit cells), total 133 tiles.

Two members of the family matter here:

* at ``S = 12.0`` the 133 tiles are feasible (the S1 ``diamond7`` template);
* at ``S0 = 7 + 7/sqrt(2) = 11.949747468305834`` exactly four contact pairs
  ("waists", one per box side) overlap by ``12 - S0 = 0.0502525``; every other
  pair has gap >= 0.

Indices follow the construction order: 0..48 are the diamond tiles (row-major
in the rotated lattice), and the 84 staircase tiles are grouped four at a time
(one per corner) as ``49 + 4*k + corner`` with ``corner in 0..3``.

Everything here is pure geometry; no public coordinates are used.
"""
from __future__ import annotations

import math

import numpy as np

M = 7
B = 7
N133 = 2 * M * (M - 1) + B * B  # 84 + 49 = 133
S0 = M + B / math.sqrt(2.0)      # 11.949747468305834

#: The eight tiles that take part in the four waist overlaps at S0.
#: pairs: (69, 71) left, (70, 72) right, (129, 130) bottom, (131, 132) top.
WAIST = (69, 71, 70, 72, 129, 130, 131, 132)

#: One corner staircase per entry (21 tiles each, interleaved in the build order).
STAIR_GROUPS = tuple(np.arange(49 + c, N133, 4, dtype=np.int64) for c in range(4))

#: A drop-4 subset that relaxes to a feasible 129 layout at S0 (see notes).
DROP4_129 = (69, 70, 129, 131)


def build(S: float = S0) -> np.ndarray:
    """Return the 133-tile box ``[0, S]^2`` layout as float64 ``(133, 3)``.

    ``build(12.0)`` is the feasible S1 ``diamond7`` template (before dropping
    two tiles); ``build(S0)`` is the four-waist near-miss.
    """
    S = float(S)
    tiles = []
    for i in range(B):
        for j in range(B):
            u, v = i - (B - 1) / 2.0, j - (B - 1) / 2.0
            tiles.append((S / 2 + (u - v) / math.sqrt(2.0),
                          S / 2 + (u + v) / math.sqrt(2.0), math.pi / 4.0))
    for i in range(M - 1):
        for j in range(M - 1 - i):
            x, y = i + 0.5, j + 0.5
            for xx, yy in ((x, y), (S - x, y), (x, S - y), (S - x, S - y)):
                tiles.append((xx, yy, 0.0))
    return np.asarray(tiles, dtype=np.float64)


def drop(a: np.ndarray, indices) -> np.ndarray:
    """Drop the given tile indices from a layout array."""
    keep = np.ones(len(a), dtype=bool)
    keep[np.asarray(tuple(indices), dtype=int)] = False
    return np.asarray(a, dtype=np.float64)[keep].copy()


def waived_pairs(S: float = S0):
    """The four overlapping pairs at ``S0`` as tile index pairs."""
    return ((69, 71), (70, 72), (129, 130), (131, 132))
