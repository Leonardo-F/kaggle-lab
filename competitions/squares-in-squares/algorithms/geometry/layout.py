"""Unit square geometry. Centre coordinates and counterclockwise radians."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
from typing import Iterable

SAT_TOLERANCE = 1e-9
CLEARANCE_SCALE = 1.00000004
MIN_SIDE_GAIN = 1e-6


@dataclass(frozen=True)
class Tile:
    x: float
    y: float
    angle: float = 0.0
    x_text: str | None = None
    y_text: str | None = None
    angle_text: str | None = None


def half_extent(angle):
    return 0.5 * (abs(math.cos(angle)) + abs(math.sin(angle)))


def layout_bounds(tiles: Iterable[Tile]) -> tuple[float, float, float, float]:
    """Return the left, bottom, right and top edges of the tiles."""
    min_x = min_y = math.inf
    max_x = max_y = -math.inf
    for tile in tiles:
        half = half_extent(tile.angle)
        min_x = min(min_x, tile.x - half)
        max_x = max(max_x, tile.x + half)
        min_y = min(min_y, tile.y - half)
        max_y = max(max_y, tile.y + half)
    return min_x, min_y, max_x, max_y


def extent(tiles: Iterable[Tile]) -> float:
    min_x, min_y, max_x, max_y = layout_bounds(tiles)
    return max(max_x - min_x, max_y - min_y)


def _intersects(a: Tile, b: Tile, tolerance: float = SAT_TOLERANCE) -> bool:
    dx, dy = b.x - a.x, b.y - a.y
    if abs(dx) >= math.sqrt(2) + tolerance or abs(dy) >= math.sqrt(2) + tolerance:
        return False
    if a.angle == b.angle == 0 and Fraction(a.angle_text or '0') == Fraction(b.angle_text or '0') == 0:
        # Do not round a submitted decimal before deciding a touching case.
        for name, distance in (("x", abs(dx)), ("y", abs(dy))):
            if distance > 1 + tolerance:
                return False
            if abs(distance - 1) <= tolerance:
                av = Fraction(getattr(a, name + '_text') or str(getattr(a, name)))
                bv = Fraction(getattr(b, name + '_text') or str(getattr(b, name)))
                if abs(bv - av) >= 1:
                    return False
        return True
    ca, sa = math.cos(a.angle), math.sin(a.angle)
    cb, sb = math.cos(b.angle), math.sin(b.angle)
    for ax, ay in ((ca, sa), (-sa, ca), (cb, sb), (-sb, cb)):
        ra = 0.5 * (abs(ca * ax + sa * ay) + abs(-sa * ax + ca * ay))
        rb = 0.5 * (abs(cb * ax + sb * ay) + abs(-sb * ax + cb * ay))
        projection = abs(dx * ax + dy * ay)
        # A borderline rotated contact is rejected conservatively; only the
        # official interval verifier can resolve it. Never forgive penetration.
        if ra + rb - projection < -tolerance:
            return False
    return True


def validate_layout(tiles: list[Tile]) -> list[tuple[int, int]]:
    """Report intersecting tile index pairs using a 2-unit spatial hash.

    Rotated near-contact pairs are included conservatively. Zero-angle contacts
    use exact decimal separation. Not equivalent to Kaggle interval certification.
    """
    if not tiles or not all(all(math.isfinite(v) for v in (t.x, t.y, t.angle)) for t in tiles):
        raise ValueError("Layout is empty or contains non-finite parameters")
    if any(abs(t.x) > 1e6 or abs(t.y) > 1e6 or abs(t.angle) > 1000 for t in tiles):
        raise ValueError("Outside local numerical limits: |x|, |y| <= 1e6; |angle| <= 1000")
    buckets: dict[tuple[int, int], list[int]] = {}
    overlaps: list[tuple[int, int]] = []
    for i, tile in enumerate(tiles):
        bx, by = math.floor(tile.x / 2), math.floor(tile.y / 2)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in buckets.get((bx + ox, by + oy), []):
                    if _intersects(tiles[j], tile):
                        overlaps.append((j, i))
        buckets.setdefault((bx, by), []).append(i)
    return overlaps


def layout_score(n: int, side: float) -> float:
    return max(0.0, side / math.sqrt(n) - 1.0)
