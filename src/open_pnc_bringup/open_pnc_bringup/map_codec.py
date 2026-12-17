"""Map decoding shared by file and documented SLAM service inputs.

No ROS dependency: geometry and pixel conventions can be checked offline.
"""
from dataclasses import dataclass
from pathlib import Path
import math

import cv2
import numpy as np
import yaml


@dataclass
class MapData:
    values: np.ndarray
    resolution: float
    origin: tuple  # x, y, z, qx, qy, qz, qw

    def __post_init__(self):
        array = np.asarray(self.values)
        if array.ndim != 2 or not array.size or not np.isin(array, [-1, 0, 100]).all():
            raise ValueError('Map data must be a nonempty 2D -1/0/100 array')
        if not math.isfinite(self.resolution) or self.resolution <= 0:
            raise ValueError('Invalid map resolution')
        if len(self.origin) != 7 or not np.isfinite(self.origin).all():
            raise ValueError('Invalid map origin')
        q = np.asarray(self.origin[3:], dtype=float)
        norm = np.linalg.norm(q)
        if norm < 1e-8:
            raise ValueError('Map origin has an invalid quaternion')
        self.origin = tuple(float(x) for x in self.origin[:3]) + tuple(float(x) for x in q / norm)
        self.values = np.ascontiguousarray(array, dtype=np.int8)


def image_occupancy(image, free_bgr=None, obstacle_bgr=None,
                    negate=0, occupied_thresh=0.65, free_thresh=0.25):
    if image is None or image.dtype != np.uint8 or image.ndim not in (2, 3):
        raise ValueError('Expected an 8-bit map PNG/PGM')
    if not 0 <= free_thresh < occupied_thresh <= 1 or negate not in (0, 1):
        raise ValueError('Invalid occupancy thresholds or negate')
    alpha = None
    if image.ndim == 3:
        if image.shape[2] not in (3, 4):
            raise ValueError('Unsupported map image channels')
        if image.shape[2] == 4:
            alpha = image[..., 3]
        image = image[..., :3]
    occ = np.full(image.shape[:2], -1, dtype=np.int8)
    if free_bgr is not None and obstacle_bgr is not None and image.ndim == 3:
        free = np.asarray(free_bgr, dtype=int)
        obstacle = np.asarray(obstacle_bgr, dtype=int)
        if (free.shape != (3,) or obstacle.shape != (3,) or
                np.any(free < 0) or np.any(free > 255) or
                np.any(obstacle < 0) or np.any(obstacle > 255) or
                np.array_equal(free, obstacle)):
            raise ValueError('Invalid free/obstacle BGR palette')
        is_free = np.all(image == free, axis=2)
        is_obstacle = np.all(image == obstacle, axis=2)
        if np.any(is_free | is_obstacle):
            occ[is_free] = 0
            occ[is_obstacle] = 100
            if alpha is not None:
                occ[alpha != 255] = -1
            return occ
    if image.ndim == 3:
        if not np.all(image[..., 0] == image[..., 1]) or not np.all(image[..., 1] == image[..., 2]):
            raise ValueError('Unknown colored map palette; configure png_free_bgr/png_obstacle_bgr')
        image = image[..., 0]
    shade = image.astype(float) / 255.0
    probability = shade if negate else 1.0 - shade
    occ[probability > occupied_thresh] = 100
    occ[probability < free_thresh] = 0
    if alpha is not None:
        occ[alpha != 255] = -1
    return occ


def file_map(map_path, origin_top_left=False):
    path = Path(map_path).expanduser()
    if path.is_dir():
        path = path / 'occupancy_map.yaml'
    meta = yaml.safe_load(path.read_text())
    if not isinstance(meta, dict):
        raise ValueError('Map YAML must contain a mapping')
    image_path = Path(meta.get('image', 'occupancy_map.png')).expanduser()
    if not image_path.is_absolute():
        image_path = path.parent / image_path
    # imdecode supports non-ASCII filesystem paths consistently.
    image = cv2.imdecode(np.frombuffer(image_path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    occ = image_occupancy(image, meta.get('free_space'), meta.get('obstacle'),
                          int(meta.get('negate', 0)), float(meta.get('occupied_thresh', 0.65)),
                          float(meta.get('free_thresh', 0.25)))
    resolution = float(meta['resolution'])
    origin = meta.get('origin', [0., 0., 0.])
    x, y, yaw = map(float, origin)
    if origin_top_left:
        # Move along the rotated map's negative Y axis, not global Y.
        x += math.sin(yaw) * occ.shape[0] * resolution
        y -= math.cos(yaw) * occ.shape[0] * resolution
    return MapData(np.flipud(occ), resolution,
                   (x, y, 0., 0., 0., math.sin(yaw/2), math.cos(yaw/2)))


def service_map(response, free_bgr=(241, 229, 224), obstacle_bgr=(189, 166, 157)):
    """Decode the manufacturer's stored-map services into a ROS grid.

    Service data already runs bottom-to-top, but map_info.origin identifies
    the top-left pixel center. Shift the origin without flipping the data.
    map_path is intentionally never read: it names an internal robot file.
    """
    if int(response.code) != 0:
        raise ValueError('Map service returned code=' + str(response.code))
    info = response.map_info
    w, h = int(info.width), int(info.height)
    data = np.asarray(response.data)
    if w > 0 and h > 0 and data.size == w*h:
        p, q = info.origin.position, info.origin.orientation
        try:
            result = MapData(data.reshape(h, w), float(info.resolution),
                             (p.x, p.y, p.z, q.x, q.y, q.z, q.w))
            x, y, z, qx, qy, qz, qw = result.origin
            if abs(qx) > 1e-5 or abs(qy) > 1e-5:
                raise ValueError('Stored map origin must be yaw-only')
            yaw = 2.0 * math.atan2(qz, qw)
            # First and last pixel centers are height-1 rows apart. This is
            # the stored-map convention, distinct from file_map's boundary
            # origin option. Keep yaw so the shift follows the map's Y axis.
            span = (h - 1) * result.resolution
            result.origin = (x + math.sin(yaw) * span,
                             y - math.cos(yaw) * span, z, qx, qy, qz, qw)
            return result
        except ValueError:
            pass  # Newer GetStoredMap may supply only PNG/grid_map_info.
    png = bytes(getattr(response, 'occupancy_map_png', b''))
    grid = getattr(response, 'grid_map_info', None)
    if not png or grid is None:
        raise ValueError('No valid OccupancyGrid data or PNG/GridMapInfo in map response')
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    occ = image_occupancy(image, free_bgr, obstacle_bgr, free_thresh=0.196)
    h, w = occ.shape
    ppm = float(grid.resolution_pixels_per_meter)
    if not math.isfinite(ppm) or ppm <= 0:
        raise ValueError('Invalid GridMapInfo pixels-per-meter')
    if int(grid.width_pixels) != w or int(grid.height_pixels) != h:
        raise ValueError('PNG dimensions disagree with GridMapInfo')
    resolution = 1.0 / ppm
    # Pixel x grows right, pixel y grows down. ROS grid rows grow up.
    x = -float(grid.world_origin_x_pixel) * resolution
    y = (float(grid.world_origin_y_pixel) - (h - 1)) * resolution
    return MapData(np.flipud(occ), resolution, (x, y, 0., 0., 0., 0., 1.))
