# open_pnc interface reference

[简体中文](../cn/interfaces.md) · [Repository home](../../README.md) · [Usage examples](usage-examples.md)

## Contents

1. [Sensors used](#1-sensors-used)
2. [Input interfaces](#2-input-interfaces)
3. [Output interfaces](#3-output-interfaces)

Names below use this repository's AimDK 1.2 launch configuration with default arguments and no namespace or remapping. They were checked against source, not against a live robot ROS graph.

## 1. Sensors used

PnC does not capture images and does not subscribe to cameras, depth images, IMU, or perception point clouds. It connects to raw sensor data in exactly one case: **with `obstacle_source=lidar`, the Nav2 ObstacleLayers subscribe directly to the chest lidar cloud**. With the default `obstacle_source=perception`, PnC touches no raw sensor topic and receives only the 2D grid computed by perception.

| Sensor | Data path | Read directly by PnC | When used |
| --- | --- | --- | --- |
| X2 front chest lidar | HAL publishes `sensor_msgs/msg/PointCloud2` on `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud` in the native `lidar_chest_front` frame | **Yes**, the Nav2 local and global ObstacleLayers subscribe directly | Only with `obstacle_source=lidar`. Use `lidar_topic` to select another `PointCloud2`; TF must connect the cloud frame to `map` |
| X2 front-facing head stereo camera | Read by upstream perception, which publishes `/open_perception/occupancy_grid` | **No**, PnC subscribes to no camera image, depth image, or perception point cloud | Only with `obstacle_source=perception` (default). PnC receives the grid only and does not enable the lidar ObstacleLayer |

The two obstacle modes are mutually exclusive; only one path is active at a time. Lidar mode clips cloud heights in the global `map` frame and does not run the perception ground segmentation. Point-cloud marking and ray clearing do not rewrite static base-map walls. See [`mode_config.py`](../../src/open_pnc_bringup/open_pnc_bringup/mode_config.py).

## 2. Input interfaces

| Interface | Type or format | Source, use, and conditions |
| --- | --- | --- |
| `/tf`, `/tf_static` | `tf2_msgs/msg/TFMessage` | External localization and robot TF providers. Open-source localization must provide a chain from `map` to `body_zup` (typically `map → camera_init → body_zup`). Closed-source localization must provide `map → base_link`; no specific intermediate frame is required. Startup requires a valid base map and fresh TF to the selected base frame, with a nonzero latest timestamp no more than about 1 second old |
| `/Odometry` or `/slam/lidar_odom` | `nav_msgs/msg/Odometry` | Defaults for open-source and closed-source localization respectively, used by the Nav2 navigator and controller. Override with `odom_topic`. An odometry topic does not replace localization TF |
| `/open_perception/occupancy_grid` | `nav_msgs/msg/OccupancyGrid` | Occupancy grid from upstream perception, subscribed only in `perception` mode. Override with `occupancy_topic`. Subscription is Best Effort, Volatile (depth 1). PnC looks up the latest TF from the grid's `header.frame_id` to `map`. If the upstream uses `base_link`, that frame must also be reachable with open-source localization. Grids already in `map` need no transform |
| `map_path` | Map YAML and image | Files readable inside the container. The default for open-source localization under `map_source=auto`; select explicitly with `file`. Relative image paths resolve from the YAML directory |
| `/aimdk_5Fmsgs/srv/GetStoredMap`, `/aimdk_5Fmsgs/srv/GetStoredMapByName` | `aimdk_msgs/srv/GetStoredMap`, `aimdk_msgs/srv/GetStoredMapByName` | AimDK SLAM map services. The default for closed-source localization under `map_source=auto`; select explicitly with `service`. PnC fetches by exactly one of `map_id` and `map_name`, retrying by the returned ID if a by-name response lacks a valid grid |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | Nav2 goal interface. Avoid sending goals during static integration checks |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Output from the Nav2 controller and behavior server, and input to this repository's velocity bridge. PnC forwards it to motion control only when the bridge is running |

Both map sources must match the map used by localization. Service maps prefer `map_info + data` and can fall back to `occupancy_map_png + grid_map_info` from the response. PnC does not read the robot-internal `map_path` in the response or automatically convert topology and virtual walls to navigation constraints. Integrators can use `GetStoredMapNames` to look up saved maps; PnC does not call it to select a map automatically.

Source: [Launch and wiring](../../src/open_pnc_bringup/launch/open_pnc.launch.py) · [Readiness check](../../src/open_pnc_bringup/open_pnc_bringup/navigation_ready.py) · [Perception fusion](../../src/open_pnc_bringup/open_pnc_bringup/ffs_map_bridge.py) · [Map client](../../src/open_pnc_bringup/open_pnc_bringup/stored_map_client.py)

## 3. Output interfaces

| Interface | Type | Publisher, use, and conditions |
| --- | --- | --- |
| `/open_pnc/static_map` | `nav_msgs/msg/OccupancyGrid` | The map bridge publishes a full grid in `map` with Reliable, Transient Local QoS (depth 1). `lidar` mode publishes the base map; `perception` mode overlays known cells from the perception grid, including free observations on static walls, and restores each cell to the base map after its observation expires. See [fusion behavior](architecture.md#2-end-to-end-sequence). `map_topic` changes both the publication and the Nav2 static-layer subscription |
| `/local_costmap/costmap`, `/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | Nav2's rolling local costmap and fixed global costmap, both in `map`, for visualization. They are distinct from the map bridge output |
| `/plan` | `nav_msgs/msg/Path` | Global path from the Nav2 planner. No path is expected without a planning request |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Internal navigation velocity output, not an MC interface. Disabling the bridge does not change the purpose of this topic |
| `/aima/mc/locomotion/velocity` | `aimdk_msgs/msg/McLocomotionVelocity` | Published by PnC to motion control (MC) only when the velocity bridge is enabled. By default, the bridge registers or enables an input source through `/aimdk_5Fmsgs/srv/SetMcInputSource` (`aimdk_msgs/srv/SetMcInputSource`). Disable the entire bridge for static checks, not just registration |

The lifecycle manager exposes the read-only status service `/lifecycle_manager/is_active` (`std_srvs/srv/Trigger`). External lifecycle control through `/lifecycle_manager/manage_nodes` is disabled by default. Automatic startup still configures and activates the managed nodes.

PnC does not broadcast localization TF. Source: [Map publisher](../../src/open_pnc_bringup/open_pnc_bringup/static_map_bridge.py) · [Nav2 parameters](../../src/open_pnc_bringup/config/nav2.yaml) · [MC velocity bridge](../../src/open_pnc_bringup/open_pnc_bringup/cmd_vel_bridge.py)
