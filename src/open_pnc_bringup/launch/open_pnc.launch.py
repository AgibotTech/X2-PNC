#!/usr/bin/env python3
"""Independent localization (open/closed) and obstacle (perception/lidar) inputs."""
from pathlib import Path
import tempfile

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, OpaqueFunction, TimerAction,
                            RegisterEventHandler, EmitEvent, LogInfo)
from launch.event_handlers import OnProcessExit, OnShutdown
from launch.events import Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

from open_pnc_bringup.mode_config import as_bool, resolve_modes, build_nav2_parameters
from open_pnc_bringup.overrides import check_nav2_overrides


ARGUMENTS = {
    'localization_source': ('open', 'open: body_zup; closed: base_link. Localization runs externally.'),
    'obstacle_source': ('perception', 'perception: FFS occupancy fusion; lidar: direct PointCloud2 ObstacleLayer.'),
    'map_source': ('auto', 'auto: open=file, closed=service; explicit file/service also accepted.'),
    'map_path': ('', 'Map YAML path for file maps; never a robot-internal service map_path.'),
    'map_id': ('', 'Closed SLAM stored map ID; select exactly one of map_id/map_name.'),
    'map_name': ('', 'Closed SLAM stored map name.'),
    'map_origin_top_left': ('false', 'Only set true for file YAMLs whose origin uses the image top-left convention.'),
    'map_topic': ('/open_pnc/static_map', 'Full navigation map output.'),
    'occupancy_topic': ('/open_perception/occupancy_grid', 'Perception-mode local OccupancyGrid input.'),
    'lidar_topic': ('', 'PointCloud2 input; empty uses the documented chest lidar HAL topic.'),
    'lidar_min_height': ('', 'ObstacleLayer minimum height in the costmap global frame; empty uses mode default.'),
    'lidar_max_height': ('', 'ObstacleLayer maximum height in the costmap global frame; empty uses mode default.'),
    'odom_topic': ('', 'Empty selects /Odometry (open) or /slam/lidar_odom (closed).'),
    'turn_rate_frame': ('', 'Empty selects camera_init (open) or map (closed); prefer continuous odom if available.'),
    'params_file': ('', 'Optional navigation YAML; empty uses the packaged current configuration.'),
    'dds_profile': ('', 'Optional DDS XML; empty preserves the sourced SDK/DDS environment.'),
    'use_cmd_vel_bridge': ('true', 'Start the MC velocity bridge.'),
    'register_input_source': ('true', 'Register/enable the MC input source when starting the velocity bridge.'),
    'readiness_timeout': ('60.0', 'Wait for the selected map and a fresh map->robot TF.'),
    'nav2_start_delay': ('0.0', 'Additional startup delay after map/TF readiness, not a substitute for readiness.'),
}


def _typed(values):
    # Numeric map names/IDs are ROS strings, not YAML-inferred integers.
    return {key: ParameterValue(value, value_type=str) if isinstance(value, str) else value
            for key, value in values.items()}


def _launch_setup(context):
    values = {key: LaunchConfiguration(key).perform(context) for key in ARGUMENTS}
    modes = resolve_modes(
        values['localization_source'], values['obstacle_source'], values['map_source'],
        values['map_path'], values['map_id'], values['map_name'], values['lidar_topic'],
        values['turn_rate_frame'], values['odom_topic'], values['lidar_min_height'],
        values['lidar_max_height'])
    check_nav2_overrides(get_package_share_directory)
    share = Path(get_package_share_directory('open_pnc_bringup'))
    source = Path(values['params_file']).expanduser() if values['params_file'] else share/'config/nav2.yaml'
    config = build_nav2_parameters(yaml.safe_load(source.read_text()), modes, values['map_topic'])
    config['cmd_vel_bridge']['ros__parameters']['register_input_source'] = as_bool(values['register_input_source'])
    use_velocity = as_bool(values['use_cmd_vel_bridge'])
    top_left = as_bool(values['map_origin_top_left'])
    timeout, delay = float(values['readiness_timeout']), float(values['nav2_start_delay'])
    if not 0 < timeout < float('inf') or not 0 <= delay < float('inf'):
        raise ValueError('readiness_timeout must be positive; nav2_start_delay must be nonnegative')
    if modes['obstacle_source'] == 'perception' and values['map_topic'] == values['occupancy_topic']:
        raise ValueError('map_topic and occupancy_topic must differ')
    with tempfile.NamedTemporaryFile(mode='w', prefix='open_pnc_', suffix='.yaml', delete=False) as stream:
        yaml.safe_dump(config, stream, sort_keys=False)
        rendered_params = stream.name
    environment = {}
    if values['dds_profile']:
        profile = Path(values['dds_profile']).expanduser().resolve()
        if not profile.is_file():
            Path(rendered_params).unlink(missing_ok=True)
            raise ValueError('DDS profile not found: ' + str(profile))
        environment = dict(FASTRTPS_DEFAULT_PROFILES_FILE=str(profile),
                           FASTDDS_DEFAULT_PROFILES_FILE=str(profile))
    common = dict(output='screen', additional_env=environment)
    map_node = Node(
        package='open_pnc_bringup',
        executable='ffs_map_bridge' if modes['obstacle_source'] == 'perception' else 'static_map_bridge',
        name='static_map_bridge', parameters=[rendered_params, _typed(dict(
            map_source=modes['map_source'], map_path=modes['map_path'],
            map_id=modes['map_id'], map_name=modes['map_name'],
            origin_top_left=top_left, map_topic=values['map_topic'], frame_id='map',
            robot_base_frame=modes['robot_base_frame'], occupancy_topic=values['occupancy_topic']))],
        **common)
    ready = Node(
        package='open_pnc_bringup', executable='navigation_ready', name='navigation_ready',
        parameters=[dict(map_topic=values['map_topic'], global_frame='map',
                         robot_base_frame=modes['robot_base_frame'], timeout=timeout)], **common)
    nav_nodes = []
    for package, executable in (
            ('nav2_controller', 'controller_server'), ('nav2_planner', 'planner_server'),
            ('nav2_behaviors', 'behavior_server'), ('nav2_bt_navigator', 'bt_navigator')):
        params = [rendered_params]
        if executable == 'bt_navigator':
            params.append(dict(default_nav_to_pose_bt_xml=str(share/'behavior_trees/open_pnc_recovery.xml')))
        nav_nodes.append(Node(package=package, executable=executable, name=executable,
                              parameters=params, **common))
    nav_nodes.append(Node(
        package='nav2_lifecycle_manager', executable='lifecycle_manager', name='lifecycle_manager',
        parameters=[rendered_params, dict(autostart=True, node_names=[
            'controller_server', 'planner_server', 'behavior_server', 'bt_navigator'])], **common))
    # Claim MC only after map and localization are ready as well.
    if use_velocity:
        nav_nodes.insert(0, Node(package='open_pnc_bringup', executable='cmd_vel_bridge',
                                 name='cmd_vel_bridge', parameters=[rendered_params], **common))

    def on_ready_exit(event, _context):
        if _context.is_shutdown:
            return []
        if event.returncode != 0:
            return [EmitEvent(event=Shutdown(reason='Map/localization readiness failed'))]
        return [TimerAction(period=delay, actions=nav_nodes)]

    def on_map_exit(event, _context):
        if _context.is_shutdown:
            return []
        return [EmitEvent(event=Shutdown(reason='Selected navigation map publisher exited'))]

    def cleanup(_context):
        Path(rendered_params).unlink(missing_ok=True)
        return []

    return [
        LogInfo(msg=f"Navigation: localization={modes['localization_source']} base={modes['robot_base_frame']} "
                    f"obstacles={modes['obstacle_source']} map={modes['map_source']}"),
        RegisterEventHandler(OnShutdown(on_shutdown=[OpaqueFunction(function=cleanup)])),
        RegisterEventHandler(OnProcessExit(target_action=ready, on_exit=on_ready_exit)),
        RegisterEventHandler(OnProcessExit(target_action=map_node, on_exit=on_map_exit)),
        map_node, ready,
    ]


def generate_launch_description():
    return LaunchDescription([
        *[DeclareLaunchArgument(key, default_value=default, description=description)
          for key, (default, description) in ARGUMENTS.items()],
        OpaqueFunction(function=_launch_setup),
    ])
