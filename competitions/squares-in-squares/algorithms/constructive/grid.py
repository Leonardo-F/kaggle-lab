"""Exact integer-grid fallback."""
import math

from algorithms.geometry.layout import Tile


def grid_layout(n: int) -> list[Tile]:
    """Feasible row-major n-tile grid using ceil(sqrt(n)) columns."""
    if not 1 <= n <= 1000:
        raise ValueError("n must lie in [1, 1000]")
    columns = math.isqrt(n)
    if columns * columns < n:
        columns += 1
    return [Tile((i % columns) + 0.5, (i // columns) + 0.5, 0.0) for i in range(n)]
