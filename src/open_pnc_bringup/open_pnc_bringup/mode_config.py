"""Resolve localization and obstacle inputs without starting ROS nodes."""
from copy import deepcopy
import math


REVISION = 'open_pnc_turn_braking_v1'
OVERRIDE_PACKAGES = (
    'nav2_controller', 'nav2_regulated_pure_pursuit_controller', 'nav2_behaviors',
    'nav2_lifecycle_manager')
OVERRIDE_REVISIONS = {package: REVISION for package in OVERRIDE_PACKAGES}
OVERRIDE_REVISIONS['nav2_lifecycle_manager'] = 'open_pnc_lifecycle_recovery_v2'
LIDAR_TOPIC = '/aima/hal/sensor/lidar_chest_front/lidar_pointcloud'


def as_bool(value):
    if str(value).lower() not in ('true', 'false'):
        raise ValueError('Expected true or false, got ' + str(value))
    return str(value).lower() == 'true'


def resolve_modes(localization_source, obstacle_source, map_source='auto',
                  map_path='', map_id='', map_name='', lidar_topic='',
                  turn_rate_frame='', odom_topic='', min_height='', max_height=''):
    if localization_source not in ('open', 'closed'):
        raise ValueError('localization_source must be open or closed')
    if obstacle_source not in ('perception', 'lidar'):
        raise ValueError('obstacle_source must be perception or lidar')
    source = {'pcd': 'file', 'disk': 'file'}.get(map_source, map_source)
    if source == 'auto':
        source = 'file' if localization_source == 'open' else 'service'
    if source not in ('file', 'service'):
        raise ValueError('map_source must be auto, file or service')
    if source == 'file' and not map_path.strip():
        raise ValueError('File maps require map_path:=/path/to/map.yaml')
    if source == 'service':
        if bool(map_id.strip()) == bool(map_name.strip()):
            raise ValueError('Service maps require exactly one of map_id or map_name')
        if map_id.strip():
            try:
                number = int(map_id)
            except ValueError as exc:
                raise ValueError('map_id must be an unsigned integer') from exc
            if not 0 <= number < 2**64:
                raise ValueError('map_id is outside uint64')
    opened = localization_source == 'open'
    # Heights are in map coordinates; defaults assume ground near map.z=-1 m.
    low = float(min_height) if str(min_height) else -0.85
    high = float(max_height) if str(max_height) else (0.5 if opened else 0.8)
    if not math.isfinite(low) or not math.isfinite(high) or low >= high:
        raise ValueError('lidar_min_height must be smaller than lidar_max_height')
    return dict(
        localization_source=localization_source, obstacle_source=obstacle_source,
        map_source=source, map_path=map_path, map_id=map_id.strip(), map_name=map_name.strip(),
        robot_base_frame='body_zup' if opened else 'base_link',
        # Only map->base_link is guaranteed by the closed SLAM interface.
        # Set turn_rate_frame:=odom when that platform provides a continuous odom frame.
        turn_rate_frame=turn_rate_frame or ('camera_init' if opened else 'map'),
        odom_topic=odom_topic or ('/Odometry' if opened else '/slam/lidar_odom'),
        lidar_topic=lidar_topic or LIDAR_TOPIC,
        lidar_min_height=low, lidar_max_height=high)


def build_nav2_parameters(base, modes, map_topic='/open_pnc/static_map'):
    """Make the two input switches orthogonal; never enable both obstacle paths."""
    params = deepcopy(base)
    frame = modes['robot_base_frame']
    for name in ('bt_navigator', 'behavior_server'):
        params[name]['ros__parameters']['robot_base_frame'] = frame
    bt = params['bt_navigator']['ros__parameters']
    bt['odom_topic'] = modes['odom_topic']
    controller = params['controller_server']['ros__parameters']
    controller['odom_topic'] = modes['odom_topic']
    controller['FollowPath']['path_turn_rate_frame'] = modes['turn_rate_frame']
    params['behavior_server']['ros__parameters']['spin_braking_rate_frame'] = modes['turn_rate_frame']
    for name in ('local_costmap', 'global_costmap'):
        costmap = params[name][name]['ros__parameters']
        costmap['robot_base_frame'] = frame
        costmap['static_layer']['map_topic'] = map_topic
        costmap.pop('obstacle_layer', None)
        costmap['plugins'] = ['static_layer', 'inflation_layer']
        if modes['obstacle_source'] == 'lidar':
            costmap['plugins'] = ['static_layer', 'obstacle_layer', 'inflation_layer']
            costmap['obstacle_layer'] = dict(
                plugin='nav2_costmap_2d::ObstacleLayer', enabled=True,
                observation_sources='lidar', combination_method=1,
                # Both the observation buffer and the layer's marking pass
                # filter height. Keep them aligned, including negative map Z.
                min_obstacle_height=modes['lidar_min_height'],
                max_obstacle_height=modes['lidar_max_height'],
                footprint_clearing_enabled=True,
                lidar=dict(
                    topic=modes['lidar_topic'], data_type='PointCloud2',
                    marking=True, clearing=True,
                    min_obstacle_height=modes['lidar_min_height'],
                    max_obstacle_height=modes['lidar_max_height'],
                    obstacle_min_range=0.1, obstacle_max_range=4.0,
                    raytrace_min_range=0.1, raytrace_max_range=5.0,
                    observation_persistence=0.0, inf_is_valid=False))
    return params
