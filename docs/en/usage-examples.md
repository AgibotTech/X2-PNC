# open_pnc usage examples

[简体中文](../cn/usage-examples.md) · [Repository home](../../README.md) · [Interface reference](interfaces.md)

## Contents

1. [Prepare for integration checks](#1-prepare-for-integration-checks)
2. [Open-source localization with a perception occupancy grid](#2-open-source-localization-with-a-perception-occupancy-grid)
3. [Open-source localization with lidar point clouds](#3-open-source-localization-with-lidar-point-clouds)
4. [Closed-source localization with a perception occupancy grid](#4-closed-source-localization-with-a-perception-occupancy-grid)
5. [Closed-source localization with lidar point clouds](#5-closed-source-localization-with-lidar-point-clouds)
6. [Read-only checks](#6-read-only-checks)
7. [Launch arguments](#7-launch-arguments)

## 1. Prepare for integration checks

1. Build with [Getting started](getting-started.md) and [load the runtime environment](getting-started.md#5-load-and-check-the-runtime-environment) in each new container Bash shell. Stop if any step fails.
2. Have the on-site operator follow the [safety notice](../../README.md#3-safety-notice) and confirm that the robot is stationary, no other source can command motion, and the hardware emergency stop is available. Keep the external localization, map, and sensor services required by the route running; do not stop `slam` when using native localization. PnC does not start the external services. All four commands below disable the velocity bridge; do not send goals or use the RViz navigation goal tool.
3. Identify the map that external localization is currently using, then prepare one of the following inputs. PnC’s map selection does not change the map used by localization.
   - **File:** Get the actual container-visible YAML path from the localization export or on-site operator. Confirm that it matches the localization map and that its `image` file is also readable inside the container (relative paths resolve from the YAML directory). Do not assume an `extra/slam` installation directory, database name, or export location. Do not pass a `.db`, PCD, or the internal `map_path` returned by a service.
   - **Service:** Confirm the current localization map with the on-site operator. To list saved maps, consult the manufacturer’s SLAM documentation for `GetStoredMapNames`. Use the real ID or name, not both. Service discovery or a list of saved maps does not identify the map currently used by localization.

All inputs below come from external providers. TF means coordinate transform; the actual `header.frame_id` of either obstacle input must be transformable to `map`.

| Route | Localization TF · default odometry | Map input | Obstacle input |
| --- | --- | --- | --- |
| `open + perception` | `map → body_zup` · `/Odometry` | YAML and image files | Fresh `OccupancyGrid`, default `/open_perception/occupancy_grid` |
| `open + lidar` | `map → body_zup` · `/Odometry` | YAML and image files | Fresh `PointCloud2`, default chest lidar topic |
| `closed + perception` | `map → base_link` · `/slam/lidar_odom` | Map service: ID | Fresh `OccupancyGrid`, default `/open_perception/occupancy_grid` |
| `closed + lidar` | `map → base_link` · `/slam/lidar_odom` | Map service: name | Fresh `PointCloud2`, default chest lidar topic |

The default chest lidar topic is `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`; lidar routes do not need the FFS perception grid. See [Launch arguments](#7-launch-arguments) if the site uses different topics or height bounds. The startup gate checks only the base map and fresh TF to the robot base, not odometry or live obstacle input.

## 2. Open-source localization with a perception occupancy grid

Enter the YAML path. If the grid frame is `base_link`, you also need `map → base_link` in addition to the localization-base TF. Run in the **PnC container · repository root**, with the environment loaded:

```bash
read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
  test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=open obstacle_source:=perception \
    "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
```

## 3. Open-source localization with lidar point clouds

Enter the YAML path. This is the getting-started route: it does not start the FFS fusion bridge. Check the cloud height bounds. Run in the **PnC container · repository root**, with the environment loaded:

```bash
read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
  test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=open obstacle_source:=lidar \
    "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
```

## 4. Closed-source localization with a perception occupancy grid

Enter the unsigned 64-bit ID of the current localization map. If perception publishes in `base_link`, it can use the same TF chain as localization. Run in the **PnC container · repository root**, with the environment loaded:

```bash
read -r -p 'Stored map ID: ' MAP_ID &&
  [[ "$MAP_ID" =~ ^[0-9]+$ ]] &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=closed obstacle_source:=perception \
    "map_id:=$MAP_ID" use_cmd_vel_bridge:=false
```

## 5. Closed-source localization with lidar point clouds

Enter the exact name of the current localization map. The quotes preserve spaces in the name. Check the cloud height bounds. Run in the **PnC container · repository root**, with the environment loaded:

```bash
read -r -p 'Stored map name: ' MAP_NAME &&
  test -n "$MAP_NAME" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=closed obstacle_source:=lidar \
    "map_name:=$MAP_NAME" use_cmd_vel_bridge:=false
```

## 6. Read-only checks

1. Read the launch terminal. `Selected map and localization TF are ready` means the base map and localization TF passed the startup gate. On timeout, check the map files or service, then check the freshness of the base TF. `Managed nodes are active` means the navigation nodes activated, not that live obstacle input is ready.
2. In a second **PnC container shell · repository root** with the same environment loaded, run these read-only commands. All four states should be `active`, and `/cmd_vel_bridge` should be absent. On a service-map route, look for the corresponding `GetStoredMap` or `GetStoredMapByName`. Finding the service does not prove the map was fetched.

   ```bash
   ros2 lifecycle get /controller_server
   ros2 lifecycle get /planner_server
   ros2 lifecycle get /behavior_server
   ros2 lifecycle get /bt_navigator
   ros2 node list
   ros2 service list -t
   ros2 topic list -t
   ```

3. In the same check terminal, run **one pair** of localization and odometry checks, for your route. Expect valid transforms and fresh data to keep arriving. If not, check the upstream service, topic, DDS, and timestamps. Use `Ctrl+C` to stop each streaming command before running the next one.

   Open-source localization:

   ```bash
   ros2 run tf2_ros tf2_echo map body_zup
   ros2 topic hz /Odometry
   ```

   Closed-source localization:

   ```bash
   ros2 run tf2_ros tf2_echo map base_link
   ros2 topic hz /slam/lidar_odom
   ```

4. In RViz on the same ROS 2 network, set the fixed frame to `map`. View `/open_pnc/static_map` and both costmaps, then check that the map aligns with localization. Add an occupancy grid display for perception or a `PointCloud2` display for lidar. Select the actual input topic and confirm continual updates and a transform from the actual message frame to `map`; for lidar, confirm that the height bounds fit the map. If you see no data, use the topic list to confirm the type. Finding a topic does not mean data is arriving.
5. Press `Ctrl+C` in the launch terminal and repeat step 2 to confirm that this launch's nodes have exited. When switching routes, launch only one at a time and recheck its map and upstream inputs. Leave external services running if other workloads still use them.

These checks inspect data and node state. They do not publish messages, send goals, change lifecycle state, or validate locomotion, obstacle avoidance, emergency stops, or goal arrival on hardware.

## 7. Launch arguments

This table lists all arguments declared by `open_pnc.launch.py`. “Empty” means the default is an empty string.

| Argument | Default | Purpose |
| --- | --- | --- |
| `localization_source` | `open` | External localization: `open` or `closed` |
| `obstacle_source` | `perception` | Obstacle source: `perception` or `lidar` |
| `map_source` | `auto` | Selects a map source from the localization mode (`open` → `file`, `closed` → `service`). Explicit `file` or `service` overrides the map source, not localization |
| `map_path` | Empty | Required for `file`: path to the map YAML |
| `map_id` | Empty | Unsigned 64-bit ID for `service`; specify exactly one of this and `map_name` |
| `map_name` | Empty | Map name for `service`; specify exactly one of this and `map_id` |
| `map_origin_top_left` | `false` | Set `true` only if the file map YAML uses the image's top-left origin convention |
| `map_topic` | `/open_pnc/static_map` | Full navigation map output; must differ from `occupancy_topic` in perception mode |
| `occupancy_topic` | `/open_perception/occupancy_grid` | Occupancy grid input in perception mode |
| `lidar_topic` | Empty | `PointCloud2` input in lidar mode; falls back to `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud` |
| `lidar_min_height` | Empty | Minimum cloud height in `map`; falls back to −0.85 m |
| `lidar_max_height` | Empty | Maximum cloud height in `map`; falls back to 0.5 m (`open`) or 0.8 m (`closed`). Must exceed the minimum |
| `odom_topic` | Empty | Odometry topic; falls back to `/Odometry` (`open`) or `/slam/lidar_odom` (`closed`) |
| `turn_rate_frame` | Empty | Turn-rate reference frame; falls back to `camera_init` (`open`) or `map` (`closed`). Can use a continuous odometry frame if the platform provides one |
| `params_file` | Empty | Custom navigation YAML; falls back to the packaged `config/nav2.yaml` |
| `dds_profile` | Empty | Readable DDS XML for child nodes; otherwise preserves the environment loaded in the terminal |
| `use_cmd_vel_bridge` | `true` | Starts the MC velocity bridge; set `false` when running static integration checks |
| `register_input_source` | `true` | Registers or enables the MC input source at bridge startup. Setting `false` does not disable the bridge or prevent velocity publication |
| `readiness_timeout` | `60.0` | Timeout for the map and fresh localization TF, in seconds; must be positive |
| `nav2_start_delay` | `0.0` | Extra delay after readiness, in seconds; nonnegative and not a substitute for the readiness check |
