"""Existing linearized contact optimization and fixed-angle LP repair."""
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from algorithms.geometry.array import enclosing_box, nearby_contacts, perpendicular

SIDE_GAIN = 1e-5
CONTACT_GAP = 1e-9
EXPORT_DILATION = 1 + 4e-9
TRUST_RADII = (.006, .003, .0015, .00075, .00025, .00006, .00001)
WIDE_RADII = (.025, .012, .005, .0015, .0003, .00005)


def linear_step(poses, side, trust, time_limit):
    n = len(poses)
    rows, cols, values, margins = [], [], [], []

    def constrain(gap, indices, derivative):
        row_indices = np.arange(len(margins), len(margins)+len(gap))[:, None]
        rows.extend(np.broadcast_to(row_indices, indices.shape).ravel())
        cols.extend(indices.ravel())
        values.extend(-derivative.ravel())
        margins.extend(gap)

    left, right, axes, projections, radius, offsets = nearby_contacts(poses, np.sqrt(2)+5*trust)
    gaps = abs(projections)-radius
    axis_index = gaps.argmax(axis=1)
    pair_index = np.flatnonzero(gaps.max(axis=1) < 6*trust)
    chosen = axis_index[pair_index]
    from_left = chosen < 2
    owner = np.where(from_left, left[pair_index], right[pair_index])
    other = np.where(from_left, right[pair_index], left[pair_index])
    direction = np.sign(projections[pair_index, chosen])
    normals = axes[pair_index, chosen]*(direction*np.where(from_left, 1, -1))[:, None]
    arms = poses[other, None, :2]+offsets[other]-poses[owner, None, :2]
    gap = np.einsum('ij,ikj->ik', normals, arms)-.5
    pair, corner = np.nonzero(gap < 7*trust)
    axis = normals[pair]
    arm = arms[pair, corner]
    own_columns = 3*owner[pair, None]+np.arange(3)
    other_columns = 3*other[pair, None]+np.arange(3)
    # Linearize the face normal and the opposite vertex independently.
    constrain(gap[pair, corner], np.column_stack((own_columns, other_columns)), np.column_stack((
        -axis, (perpendicular(axis)*arm).sum(axis=1),
        axis, (axis*perpendicular(offsets[other[pair], corner])).sum(axis=1),
    )))

    points = poses[:, None, :2]+offsets
    for axis in (0, 1):
        for sign in (1, -1):
            upper_wall = sign == -1
            gap = sign*(points[:, :, axis]-side*upper_wall)
            index, corner = np.nonzero(gap < 4*trust)
            columns = np.column_stack((3*index+axis, 3*index+2, np.full(len(index), 3*n)))
            delta_angle = perpendicular(offsets[index, corner])[:, axis]
            constrain(gap[index, corner], columns, np.column_stack((
                np.full(len(index), sign), sign*delta_angle, np.full(len(index), upper_wall),
            )))

    matrix = coo_matrix((values, (rows, cols)), shape=(len(margins), 3*n+1)).tocsr()
    objective = np.zeros(3*n+1)
    objective[-1] = 1
    options = {'primal_feasibility_tolerance': 1e-9, 'dual_feasibility_tolerance': 1e-9}
    if time_limit:
        options['time_limit'] = time_limit
    result = linprog(objective, A_ub=matrix, b_ub=margins, bounds=(-trust, trust),
                     method='highs', options=options)
    if result.success and result.x[-1] < -1e-9:
        return result.x[:-1].reshape(n, 3)
    return None


def separate(poses):
    _, _, _, projections, radius, _ = nearby_contacts(poses, np.sqrt(2)+1e-7)
    needed = (radius+CONTACT_GAP)/np.maximum(abs(projections), 1e-9)
    poses[:, :2] *= needed.min(axis=1).max(initial=1.)
    return enclosing_box(poses)


def quench(poses, time_limit=0, *, radii=TRUST_RADII, steps=8):
    poses, side = enclosing_box(poses)
    for trust in radii:
        for _ in range(steps):
            step = linear_step(poses, side, trust, time_limit)
            if step is None:
                break
            candidate, next_side = separate(poses+step)
            if next_side >= side-2e-8:
                break
            poses, side = candidate, next_side
    return poses, side


CLEARANCE = 2e-8


def repair(poses, trust):
    """At fixed angles, choose a separating face per pair and solve for centers."""
    poses, side = enclosing_box(poses)
    n = len(poses)
    left, right, axes, projections, radius, offsets = nearby_contacts(
        poses, np.sqrt(2) + 2 * np.sqrt(2) * trust + CLEARANCE,
    )
    gaps = abs(projections) - radius
    active = np.flatnonzero(gaps.max(axis=1) <= 2 * np.sqrt(2) * trust + CLEARANCE)
    faces = gaps[active].argmax(axis=1)
    normals = axes[active, faces] * np.sign(projections[active, faces])[:, None]
    indices = np.column_stack((
        2 * left[active, None] + np.arange(2),
        2 * right[active, None] + np.arange(2),
    )).ravel()
    rows = np.repeat(np.arange(len(active)), 4).tolist()
    cols = indices.tolist()
    data = np.column_stack((normals, -normals)).ravel().tolist()
    limits = (gaps[active, faces] - CLEARANCE).tolist()

    half = offsets.max(axis=1)
    bounds = []
    for i, center in enumerate(poses[:, :2]):
        for axis in range(2):
            index = 2 * i + axis
            bounds.append((max(-trust, half[i, axis] - center[axis]), trust))
            rows.extend((len(limits), len(limits)))
            cols.extend((index, 2 * n))
            data.extend((1., -1.))
            limits.append(side - center[axis] - half[i, axis])

    bounds.append((-trust, 3 * trust))
    objective = np.zeros(2 * n + 1)
    objective[-1] = 1
    matrix = coo_matrix((data, (rows, cols)), shape=(len(limits), 2 * n + 1)).tocsr()
    result = linprog(
        objective, A_ub=matrix, b_ub=limits, bounds=bounds, method='highs',
        options={'primal_feasibility_tolerance': 1e-9, 'dual_feasibility_tolerance': 1e-9},
    )
    if not result.success:
        return None
    poses[:, :2] += result.x[:-1].reshape(n, 2)
    return enclosing_box(poses)


def optimize(work):
    n, seed, steps = work
    best, side = enclosing_box(seed)
    for trust in (.025, .010, .003, .0005):
        for _ in range(steps):
            delta = linear_step(best, side, trust, 0)
            start = best if delta is None else best + delta
            candidate = repair(start, 2 * trust)
            if candidate is None or candidate[1] >= side - 3e-8:
                if delta is None:
                    break
                candidate = repair(best, 2 * trust)
                if candidate is None or candidate[1] >= side - 3e-8:
                    break
            best, side = candidate
    return n, best, side
