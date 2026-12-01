"""Vectorized square vertices and SAT projections for optimization."""
import numpy as np
from scipy.spatial import cKDTree


VERTICES = np.array([[-.5, -.5], [-.5, .5], [.5, -.5], [.5, .5]])


def perpendicular(vectors):
    return np.stack((-vectors[..., 1], vectors[..., 0]), axis=-1)


def vertices(poses):
    axis = np.stack((np.cos(poses[:, 2]), np.sin(poses[:, 2])), axis=1)
    normal = perpendicular(axis)
    offsets = axis[:, None, :]*VERTICES[None, :, :1] + normal[:, None, :]*VERTICES[None, :, 1:]
    return axis, normal, offsets


def enclosing_box(poses):
    points = poses[:, None, :2] + vertices(poses)[2]
    low, high = points.min(axis=(0, 1)), points.max(axis=(0, 1))
    return np.column_stack((poses[:, :2]-low, poses[:, 2])), max(high-low)


def nearby_contacts(poses, distance):
    axis, normal, offsets = vertices(poses)
    left, right = cKDTree(poses[:, :2]).query_pairs(distance, output_type='ndarray').T
    axes = np.stack((axis[left], normal[left], axis[right], normal[right]), axis=1)
    displacement = poses[right, :2]-poses[left, :2]
    projections = np.einsum('ij,iaj->ia', displacement, axes)
    radius = .5 + np.concatenate((
        np.einsum('iaj,ikj->iak', axes[:, :2], offsets[right]).max(axis=2),
        np.einsum('iaj,ikj->iak', axes[:, 2:], offsets[left]).max(axis=2),
    ), axis=1)
    return left, right, axes, projections, radius, offsets
