"""Validate-aware growth + shrink-and-resolve circle packing for n=26 circles."""

import multiprocessing as mp

import numpy as np


def evaluate_single(args):
    c, i, radii = args
    x, y = c[i]
    best = min(x, y, 1.0 - x, 1.0 - y)
    n = len(radii)
    d = np.sqrt((c[:, 0] - x) ** 2 + (c[:, 1] - y) ** 2)
    d[i] = np.inf
    room = d - radii
    best = min(best, float(np.min(room)))
    return best


def resolve(centers, radii, n, iters=60):
    c = centers.copy()
    r = radii.copy()
    for _ in range(iters):
        new_centers = c.copy()
        for i in range(n):
            x, y = c[i]
            ri = r[i]
            shift_x = 0.0
            shift_y = 0.0
            for j in range(n):
                if i == j:
                    continue
                dx = x - c[j, 0]
                dy = y - c[j, 1]
                d = np.sqrt(dx * dx + dy * dy)
                overlap = ri + r[j] - d
                if overlap > 0:
                    if d < 1e-12:
                        dx = 1e-6 * (i - j)
                        dy = 1e-6
                        d = np.sqrt(dx * dx + dy * dy)
                    w = 0.5
                    shift_x = shift_x + w * (dx / d) * overlap
                    shift_y = shift_y + w * (dy / d) * overlap
            new_centers[i] = [x - shift_x, y - shift_y]
            new_centers[i, 0] = min(max(new_centers[i, 0], ri), 1.0 - ri)
            new_centers[i, 1] = min(max(new_centers[i, 1], ri), 1.0 - ri)
        c = new_centers
    return c, r


def max_feasible_radii(centers, radii):
    r = radii.copy()
    n = len(r)
    for i in range(n):
        x, y = centers[i]
        b = min(x, y, 1.0 - x, 1.0 - y)
        if r[i] > b:
            r[i] = b
    for i in range(n):
        for j in range(i + 1, n):
            d = np.sqrt(np.sum((centers[i] - centers[j]) ** 2))
            s = r[i] + r[j]
            if s > d and s > 0:
                scale = d / s
                r[i] *= scale
                r[j] *= scale
    r = np.maximum(r, 0.0)
    return r


def score_of(centers, radii, n):
    feas = max_feasible_radii(centers, radii)
    return float(np.sum(feas)), feas


def grow_and_resolve(centers, radii, n, rounds=40, grow=0.004, shrink=0.98):
    c = centers.copy()
    r = radii.copy()
    best_score, best_feas = score_of(c, r, n)
    best_c = c.copy()
    best_radii = best_feas.copy()

    pool = mp.Pool(processes=4)
    try:
        for _ in range(rounds):
            # Grow radii and resolve overlapping violations
            r = r + grow
            c, r = resolve(c, r, n)
            r = max_feasible_radii(c, r)
            sc, feas = score_of(c, r, n)
            if sc > best_score:
                best_score = sc
                best_c = c.copy()
                best_radii = feas.copy()

            # Multiprocessing pool evaluation of per-circle room
            slack = pool.map(evaluate_single, [(c, i, r) for i in range(n)])
            slack = np.array(slack)

            # Shrink-and-resolve stage
            r_shrunk = r * shrink
            c2, r2 = resolve(c, r_shrunk, n)
            r2 = max_feasible_radii(c2, r2)
            sc2, feas2 = score_of(c2, r2, n)
            if sc2 > best_score:
                best_score = sc2
                best_c = c2.copy()
                best_radii = feas2.copy()

            # Re-estimate radii from boundary and pair slacks
            r_max = np.minimum(r.max(), 1.0)
            if np.min(slack) < -1e-6:
                r = r + 0.5 * np.min(slack)
            else:
                r = r + grow
            r = np.clip(r, 0.0, r_max)
            c = c2.copy()

            # Re-grow from best configuration conservatively
            r_shrunk = best_radii * shrink
            c, r = resolve(best_c.copy(), r_shrunk, n)
    finally:
        pool.close()
        pool.join()

    return best_c, best_radii, best_score


def solution():
    """
    Construct a specific arrangement of 26 circles in a unit square
    that attempts to maximize the sum of their radii.

    Returns:
        Tuple of (centers, radii, sum_of_radii)
        centers: np.array of shape (26, 2) with (x, y) coordinates
        radii: np.array of shape (26) with radius of each circle
        sum_of_radii: Sum of all radii
    """
    n = 26
    rng = np.random.default_rng(12345)

    # Jittered 5x5 grid plus one central point
    pts = []
    for gx in range(5):
        for gy in range(5):
            x = 0.1 + 0.8 * gx / 4.0
            y = 0.1 + 0.8 * gy / 4.0
            x += rng.uniform(-0.02, 0.02)
            y += rng.uniform(-0.02, 0.02)
            pts.append([x, y])
    pts.append([0.5, 0.5])
    centers = np.array(pts[:n], dtype=float)
    centers = np.clip(centers, 0.05, 0.95)

    # Initialize feasible radii from boundary distance
    radii = np.min(
        np.stack(
            [centers[:, 0], centers[:, 1], 1.0 - centers[:, 0], 1.0 - centers[:, 1]],
            axis=1,
        ),
        axis=1,
    )
    radii = max_feasible_radii(centers, radii)

    best_c, best_r, best_score = grow_and_resolve(centers, radii, n)

    centers = best_c
    radii = np.maximum(best_r, 0.0)
    radii = max_feasible_radii(centers, radii)
    return centers, radii, float(np.sum(radii))
