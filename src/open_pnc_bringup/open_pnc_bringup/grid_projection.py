"""Inverse-sample a local occupancy plane into the affected global-map ROI."""
import numpy as np


def rotation_matrix(q):
    a = np.asarray(q, dtype=float)
    norm = np.linalg.norm(a)
    if a.shape != (4,) or not np.isfinite(a).all() or norm < 1e-8:
        raise ValueError('Invalid quaternion')
    x, y, z, w = a / norm
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def project_cells(base, base_origin, base_rot, base_resolution,
                  source, source_origin, source_rot, source_resolution):
    if (source.ndim != 2 or not source.size or source_resolution <= 0 or
            not np.isfinite(source_resolution)):
        raise ValueError('Invalid source grid')
    origin = np.asarray(source_origin, dtype=float)[:2]
    rot = np.asarray(source_rot, dtype=float)[:2, :2]
    if not np.isfinite(origin).all() or not np.isfinite(rot).all() or abs(np.linalg.det(rot)) < 1e-6:
        raise ValueError('Invalid or edge-on source plane')
    h, w = source.shape
    corners = np.array([[0., 0.], [w*source_resolution, 0.],
                        [0., h*source_resolution], [w*source_resolution, h*source_resolution]])
    corners = (corners @ rot.T + origin - base_origin) @ base_rot
    lo = np.floor(corners.min(axis=0)/base_resolution).astype(np.int64)-1
    hi = np.ceil(corners.max(axis=0)/base_resolution).astype(np.int64)+1
    c0, r0 = max(0, int(lo[0])), max(0, int(lo[1]))
    c1, r1 = min(base.shape[1], int(hi[0])), min(base.shape[0], int(hi[1]))
    if c0 >= c1 or r0 >= r1:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int8)
    yy, xx = np.mgrid[r0:r1, c0:c1]
    local = np.stack(((xx+.5)*base_resolution, (yy+.5)*base_resolution), axis=-1)
    world = local @ base_rot.T + base_origin
    xy = (world-origin) @ np.linalg.inv(rot).T
    ci = np.floor(xy[..., 0]/source_resolution).astype(np.int64)
    ri = np.floor(xy[..., 1]/source_resolution).astype(np.int64)
    inside = (ci >= 0) & (ci < w) & (ri >= 0) & (ri < h)
    rr, cc = np.nonzero(inside)
    values = source[ri[inside], ci[inside]]
    # Known perception cells override the base map, including static walls.
    # Unknown cells leave the previous observation and its expiry unchanged.
    known = (values == 0) | (values == 100)
    return ((rr[known]+r0)*base.shape[1]+cc[known]+c0).astype(np.int64), values[known]
