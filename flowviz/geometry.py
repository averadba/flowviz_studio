"""Pure-numpy geometry used by custom-drawn charts (chord, ribbons, bundling, packing, streams)."""
from __future__ import annotations

import math

import numpy as np


def bezier(points: np.ndarray, n: int = 40) -> np.ndarray:
    """Evaluate a Bezier curve of arbitrary degree (De Casteljau) at n points."""
    pts = np.asarray(points, dtype=float)
    t = np.linspace(0, 1, n)[:, None]
    work = np.repeat(pts[None, :, :], n, axis=0)
    while work.shape[1] > 1:
        work = (1 - t[:, :, None]) * work[:, :-1, :] + t[:, :, None] * work[:, 1:, :]
    return work[:, 0, :]


def bspline(control: np.ndarray, n: int = 60, beta: float = 0.85) -> np.ndarray:
    """Holten-style bundled curve: straighten control points by (1-beta), then uniform cubic B-spline."""
    p = np.asarray(control, dtype=float)
    if len(p) < 3:
        return np.linspace(p[0], p[-1], n)
    first, last = p[0], p[-1]
    k = np.arange(len(p))[:, None] / (len(p) - 1)
    p = beta * p + (1 - beta) * (first + k * (last - first))
    # clamp ends so the curve reaches the nodes
    p = np.vstack([p[0], p[0], p, p[-1], p[-1]])
    seg = len(p) - 3
    per = max(n // seg, 3)
    out = []
    t = np.linspace(0, 1, per, endpoint=False)
    for i in range(seg):
        p0, p1, p2, p3 = p[i : i + 4]
        b0 = (1 - t) ** 3 / 6
        b1 = (3 * t**3 - 6 * t**2 + 4) / 6
        b2 = (-3 * t**3 + 3 * t**2 + 3 * t + 1) / 6
        b3 = t**3 / 6
        out.append(b0[:, None] * p0 + b1[:, None] * p1 + b2[:, None] * p2 + b3[:, None] * p3)
    out.append(p[-1][None, :])
    return np.vstack(out)


def polar(r: float, a: float) -> tuple[float, float]:
    return r * math.cos(a), r * math.sin(a)


def arc_points(r: float, a0: float, a1: float, n: int = 30) -> np.ndarray:
    a = np.linspace(a0, a1, max(n, 2))
    return np.c_[r * np.cos(a), r * np.sin(a)]


def annular_sector(r0: float, r1: float, a0: float, a1: float, n: int = 30) -> np.ndarray:
    outer = arc_points(r1, a0, a1, n)
    inner = arc_points(r0, a1, a0, n)
    return np.vstack([outer, inner, outer[:1]])


def ribbon(r: float, s0: float, s1: float, t0: float, t1: float, curvature: float = 0.0, n: int = 30) -> np.ndarray:
    """Chord ribbon between arc [s0,s1] and arc [t0,t1] on a circle of radius r.

    curvature 0 pulls control points to the center (classic chord); larger values keep them outward.
    """
    c = r * curvature
    src = arc_points(r, s0, s1, n // 2)
    tgt = arc_points(r, t0, t1, n // 2)
    ctrl = lambda a, b: np.array(polar(c, (a + b) / 2)) if c else np.zeros(2)  # noqa: E731
    q1 = bezier(np.array([src[-1], ctrl(s1, t0), tgt[0]]), n)
    q2 = bezier(np.array([tgt[-1], ctrl(t1, s0), src[0]]), n)
    return np.vstack([src, q1, tgt, q2])


def flow_band(x0: float, y0a: float, y0b: float, x1: float, y1a: float, y1b: float, curvature: float = 0.5, n: int = 30) -> np.ndarray:
    """Horizontal band (alluvial/sankey style) from vertical span at x0 to span at x1."""
    dx = (x1 - x0) * curvature
    top = bezier(np.array([[x0, y0a], [x0 + dx, y0a], [x1 - dx, y1a], [x1, y1a]]), n)
    bot = bezier(np.array([[x1, y1b], [x1 - dx, y1b], [x0 + dx, y0b], [x0, y0b]]), n)
    return np.vstack([top, bot, top[:1]])


# ---------------------------------------------------------------- circle packing
def _place(a, b, r):
    """Place circle of radius r tangent to circles a and b (each (x, y, r))."""
    ax, ay, ar = a
    bx, by, br = b
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    d = math.sqrt(d2) or 1e-9
    ra, rb = ar + r, br + r
    x = (d2 + ra * ra - rb * rb) / (2 * d)
    h = math.sqrt(max(ra * ra - x * x, 0.0))
    return ax + (x * dx - h * dy) / d, ay + (x * dy + h * dx) / d


def pack_siblings(radii: list[float]) -> list[tuple[float, float]]:
    """Greedy tangent placement of circles around the origin without overlaps.

    For each new circle, try every pair of placed circles and pick the non-overlapping
    candidate position nearest the origin. Deterministic, O(n^3) — fine for <= ~150 siblings.
    """
    pos: list[tuple[float, float, float]] = []
    for i, r in enumerate(radii):
        if i == 0:
            pos.append((0.0, 0.0, r))
            continue
        if i == 1:
            pos.append((pos[0][2] + r, 0.0, r))
            continue
        best, best_d = None, float("inf")
        for j in range(len(pos)):
            for k in range(len(pos)):
                if j == k:
                    continue
                x, y = _place(pos[j], pos[k], r)
                dd = x * x + y * y
                if dd >= best_d:
                    continue
                if all((x - px) ** 2 + (y - py) ** 2 >= (pr + r) ** 2 - 1e-6 for px, py, pr in pos):
                    best, best_d = (x, y), dd
        if best is None:  # fallback ring placement
            ang = i * 2.399963
            rr = max(math.hypot(px, py) + pr for px, py, pr in pos) + r
            best = (rr * math.cos(ang), rr * math.sin(ang))
        pos.append((best[0], best[1], r))
    # recenter on the enclosing circle's approximate center
    cx = (min(p[0] - p[2] for p in pos) + max(p[0] + p[2] for p in pos)) / 2
    cy = (min(p[1] - p[2] for p in pos) + max(p[1] + p[2] for p in pos)) / 2
    return [(p[0] - cx, p[1] - cy) for p in pos]


def enclose_radius(centers, radii) -> float:
    return max((math.hypot(x, y) + r for (x, y), r in zip(centers, radii)), default=0.0)


# ---------------------------------------------------------------- streamgraph
def stream_baseline(values: np.ndarray, method: str) -> np.ndarray:
    """values: (layers, time). Returns baseline g0 per time step (Byron & Wattenberg)."""
    n, _ = values.shape
    total = values.sum(axis=0)
    if method == "zero":
        return np.zeros(values.shape[1])
    if method == "silhouette":
        return -total / 2
    if method == "expand":
        return np.zeros(values.shape[1])
    # wiggle: minimize weighted wiggle
    g = np.zeros(values.shape[1])
    i = np.arange(1, n + 1)[:, None]
    g[0] = -(((n - i + 1) * values[:, :1]).sum()) / (n + 1)
    for t in range(1, values.shape[1]):
        df = values[:, t] - values[:, t - 1]
        g[t] = g[t - 1] - ((n - np.arange(n) - 0.5) * df).sum() / (n + 1)
    # center the result
    return g - (g + total / 2).mean() + 0 * total


def smooth(y: np.ndarray, window: int) -> np.ndarray:
    if window <= 1 or len(y) < 3:
        return y
    k = np.ones(window) / window
    pad = window // 2
    yp = np.pad(y, (pad, window - 1 - pad), mode="edge")
    return np.convolve(yp, k, mode="valid")
