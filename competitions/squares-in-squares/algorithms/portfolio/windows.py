"""Rotate and crop a source layout using convex support and window masks."""
import math

import numpy as np
from scipy.spatial import ConvexHull

from algorithms.geometry.array import enclosing_box, vertices

EXPORT_CLEARANCE = 1 + 12e-9
MIN_GAIN = 1e-6
# Test small rotations where cropping has room to exchange boundary tiles.
WINDOW_ANGLES = np.radians((0, -.5, .5, -1, 1, -2, 2, -3, 3))


def layout_side(poses):
    return enclosing_box(poses)[1]


def rotate(poses, angle):
    sine, cosine = math.sin(angle), math.cos(angle)
    result = poses.copy()
    result[:, :2] = poses[:, :2] @ np.array([[cosine, sine], [-sine, cosine]])
    result[:, 2] += angle
    return result


def tighten_rotation(poses):
    """Minimize the enclosing square over all rigid rotations.

    Between convex-hull edge directions the extreme vertices are fixed. Both
    spans are concave there, so the only interior candidate is where they meet.
    """
    points = (poses[:, None, :2] + vertices(poses)[2]).reshape(-1, 2)
    hull = points[ConvexHull(points).vertices]
    edges = np.roll(hull, -1, axis=0) - hull
    quarter = math.pi / 2
    ends = np.unique(np.r_[0., np.arctan2(edges[:, 1], edges[:, 0]) % quarter, quarter])
    midpoints = (ends[1:] + ends[:-1]) / 2
    axes = np.stack((np.cos(midpoints), np.sin(midpoints)), axis=1)
    projections = axes @ hull.T
    normal_projections = np.stack((-axes[:, 1], axes[:, 0]), axis=1) @ hull.T
    dx = hull[projections.argmax(axis=1)] - hull[projections.argmin(axis=1)]
    dy = hull[normal_projections.argmax(axis=1)] - hull[normal_projections.argmin(axis=1)]
    equal = np.arctan2(dy[:, 1] - dx[:, 0], dx[:, 1] + dy[:, 0]) % math.pi
    angles = np.r_[ends[:-1], equal[(equal > ends[:-1]) & (equal < ends[1:])]]
    axes = np.stack((np.cos(angles), np.sin(angles)), axis=1)
    sides = np.maximum(np.ptp(axes @ hull.T, axis=1),
                       np.ptp(np.stack((-axes[:, 1], axes[:, 0]), axis=1) @ hull.T, axis=1))
    i = sides.argmin()
    return rotate(poses, -angles[i]), sides[i]


class Windows:
    """Compact bit masks for the squares inside candidate axis-aligned windows."""

    def __init__(self, poses):
        half = (np.abs(np.cos(poses[:, 2])) + np.abs(np.sin(poses[:, 2]))) / 2
        self.poses = poses
        self.axes = []
        for coordinate in poses[:, :2].T:
            low = coordinate - half
            high = coordinate + half
            order = low.argsort()
            reverse = high.argsort()[::-1]
            self.axes.append((low[order], order.tolist(), high[reverse], reverse.tolist()))

    @staticmethod
    def exclusions(axis, side, budget):
        low, order, high, reverse = axis
        if high[0] - low[0] <= side:
            return [0]
        masks = []
        left = 0
        for index in range(budget + 1):
            if index == 0 or low[index] != low[index - 1]:
                mask = left
                limit = low[index] + side
                for edge, tile in zip(high, reverse):
                    if edge <= limit:
                        masks.append(mask)
                        break
                    mask |= 1 << tile
                    if mask.bit_count() > budget:
                        break
            left |= 1 << order[index]
        return masks

    def fit(self, n, side):
        budget = len(self.poses) - n
        x_masks = self.exclusions(self.axes[0], side, budget)
        if x_masks:
            for y_mask in self.exclusions(self.axes[1], side, budget):
                for x_mask in x_masks:
                    omitted = x_mask | y_mask
                    if omitted.bit_count() <= budget:
                        return omitted
        return None

    def crop(self, n, limit):
        mask = self.fit(n, limit)
        if mask is None:
            return None
        lo, hi = math.sqrt(n), limit
        for _ in range(20):
            mid = (lo + hi) / 2
            result = self.fit(n, mid)
            if result is None:
                lo = mid
            else:
                hi, mask = mid, result
        indices = [i for i in range(len(self.poses)) if not (mask >> i) & 1]
        return self.poses[indices[:n]]
