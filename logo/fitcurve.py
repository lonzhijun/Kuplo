"""Closed-curve fitting: smooth contour -> compact cubic bezier loops.

Implements Philip Schneider's "An Algorithm for Automatically Fitting
Digitized Curves" (Graphics Gems, 1990) for closed contours, so traced
edges become long, confident curves instead of pixel stair-steps.
"""
import numpy as np


def _bern3(u):
    v = 1.0 - u
    return v * v * v, 3 * u * v * v, 3 * u * u * v, u * u * u


def _bez(ctrl, t):
    b0, b1, b2, b3 = _bern3(t)
    return b0 * ctrl[0] + b1 * ctrl[1] + b2 * ctrl[2] + b3 * ctrl[3]


def _bez_deriv(ctrl, t):
    v = 1.0 - t
    return (3 * v * v * (ctrl[1] - ctrl[0])
            + 6 * v * t * (ctrl[2] - ctrl[1])
            + 3 * t * t * (ctrl[3] - ctrl[2]))


def _chord_params(pts):
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    u = np.concatenate([[0.0], np.cumsum(d)])
    if u[-1] <= 0:
        return np.linspace(0, 1, len(pts))
    return u / u[-1]


def _generate_bezier(pts, u, t1, t2):
    first, last = pts[0], pts[-1]
    c00 = c01 = c11 = x0 = x1 = 0.0
    for p, uu in zip(pts, u):
        b0, b1, b2, b3 = _bern3(uu)
        a1 = t1 * b1
        a2 = t2 * b2
        c00 += a1 @ a1
        c01 += a1 @ a2
        c11 += a2 @ a2
        tmp = p - ((first * (b0 + b1)) + (last * (b2 + b3)))
        x0 += a1 @ tmp
        x1 += a2 @ tmp

    det = c00 * c11 - c01 * c01
    seg_len = np.linalg.norm(last - first)
    eps = 1e-6 * seg_len
    alpha_l = alpha_r = 0.0
    if abs(det) > 1e-12:
        alpha_l = (x0 * c11 - x1 * c01) / det
        alpha_r = (c00 * x1 - c01 * x0) / det
    if alpha_l < eps or alpha_r < eps:
        alpha_l = alpha_r = seg_len / 3.0
    return np.array([first, first + t1 * alpha_l,
                     last + t2 * alpha_r, last])


def _nearest_t(ctrl, p, u):
    """One Newton step to refine a point's parameter on the curve."""
    q = _bez(ctrl, u)
    d1 = _bez_deriv(ctrl, u)
    d2 = (6 * (1 - u) * (ctrl[2] - 2 * ctrl[1] + ctrl[0])
          + 6 * u * (ctrl[3] - 2 * ctrl[2] + ctrl[1]))
    num = (q - p) @ d1
    den = d1 @ d1 + (q - p) @ d2
    if abs(den) < 1e-12:
        return u
    return float(np.clip(u - num / den, 0.0, 1.0))


def _max_error(pts, ctrl, u):
    worst, split = 0.0, len(pts) // 2
    for i in range(1, len(pts) - 1):
        q = _bez(ctrl, u[i])
        e = np.linalg.norm(q - pts[i])
        if e > worst:
            worst, split = e, i
    return worst, split


def fit(pts, error, t1=None, t2=None, depth=0):
    """Fit one open run of points. Returns list of (4,2) control arrays."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) == 2:
        d = (pts[1] - pts[0]) / 3.0
        return [np.array([pts[0], pts[0] + d, pts[1] - d, pts[1]])]
    if len(pts) < 2:
        return []
    u = _chord_params(pts)
    if t1 is None:
        t1 = pts[1] - pts[0]
        t1 /= np.linalg.norm(t1) + 1e-12
    if t2 is None:
        t2 = pts[-2] - pts[-1]
        t2 /= np.linalg.norm(t2) + 1e-12

    ctrl = _generate_bezier(pts, u, t1, t2)
    err, split = _max_error(pts, ctrl, u)
    if err <= error:
        return [ctrl]
    if err <= error * 4 and depth < 8:
        for _ in range(3):
            u = np.array([_nearest_t(ctrl, p, uu) for p, uu in zip(pts, u)])
            ctrl = _generate_bezier(pts, u, t1, t2)
            err, split = _max_error(pts, ctrl, u)
            if err <= error:
                return [ctrl]
    if depth > 16 or split <= 1 or split >= len(pts) - 2:
        return [ctrl]
    left = fit(pts[:split + 1], error, t1, None, depth + 1)
    right = fit(pts[split:], error, None, t2, depth + 1)
    return left + right


def _resample(pts, step):
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(d)])
    total = s[-1]
    if total < step * 3:
        return pts
    n = max(int(total / step), 8)
    targets = np.linspace(0, total, n, endpoint=False)
    out = np.empty((n, 2))
    out[:, 0] = np.interp(targets, s, pts[:, 0])
    out[:, 1] = np.interp(targets, s, pts[:, 1])
    return out


def _smooth_loop(pts, sigma):
    from scipy.ndimage import gaussian_filter1d
    return np.column_stack([
        gaussian_filter1d(pts[:, 0], sigma, mode="wrap"),
        gaussian_filter1d(pts[:, 1], sigma, mode="wrap"),
    ])


def _curvature(pts, k=6):
    a = pts - np.roll(pts, k, axis=0)
    b = np.roll(pts, -k, axis=0) - pts
    la = np.linalg.norm(a, axis=1) + 1e-9
    lb = np.linalg.norm(b, axis=1) + 1e-9
    cos = np.clip((a * b).sum(1) / (la * lb), -1, 1)
    return np.arccos(cos) / ((la + lb) / 2.0)


def _adaptive_smooth(pts, sigma, step):
    """Smooth flat runs hard, keep high-curvature corners close to the source."""
    from scipy.ndimage import gaussian_filter1d
    sm = _smooth_loop(pts, sigma / step)
    k = _curvature(np.column_stack([
        gaussian_filter1d(pts[:, 0], 1.0, mode="wrap"),
        gaussian_filter1d(pts[:, 1], 1.0, mode="wrap")]))
    k = gaussian_filter1d(k, 3.0 / step, mode="wrap")
    # radius of curvature in px -> keep corners sharper than ~14px radius
    w = np.clip((k * 14.0 - 0.35) / 0.9, 0.0, 1.0)[:, None]
    return pts * w + sm * (1.0 - w)


def _flattest_index(pts, k=12):
    n = len(pts)
    best, best_i = 1e9, 0
    for i in range(n):
        a = pts[(i - k) % n] - pts[i]
        b = pts[(i + k) % n] - pts[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        if la < 1e-9 or lb < 1e-9:
            continue
        ang = abs(np.arccos(np.clip(a @ b / (la * lb), -1, 1)))
        if ang < best:
            best, best_i = ang, i
    return best_i


def fit_loop(points, error=0.4, smooth=2.0, step=1.5):
    """Smooth a closed contour and return compact cubic bezier segments."""
    pts = np.asarray(points, dtype=float)
    if len(pts) < 4:
        return []
    pts = _resample(pts, step)
    pts = _adaptive_smooth(pts, smooth, step)
    i0 = _flattest_index(pts)
    pts = np.roll(pts, -i0, axis=0)
    loop = np.vstack([pts, pts[0]])

    t_start = loop[1] - loop[0]
    t_start /= np.linalg.norm(t_start) + 1e-12
    t_end = loop[-2] - loop[-1]
    t_end /= np.linalg.norm(t_end) + 1e-12
    return fit(loop, error, t_start, t_end)


def segments_to_d(segs, precision=1):
    if not segs:
        return ""
    fmt = f"{{:.{precision}f}}"
    parts = [f"M{fmt.format(segs[0][0][0])},{fmt.format(segs[0][0][1])}"]
    for c in segs:
        parts.append(
            "C" + " ".join(
                f"{fmt.format(p[0])},{fmt.format(p[1])}" for p in c[1:]))
    parts.append("Z")
    return "".join(parts)


def loop_to_d(points, error=0.4, smooth=2.0, step=1.5, precision=1):
    return segments_to_d(fit_loop(points, error, smooth, step), precision)
