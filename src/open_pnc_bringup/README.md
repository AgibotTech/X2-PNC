# open_pnc_bringup

**English** | [简体中文](README-cn.md) | [Module home](../../README.md)

This package provides the navigation launch configuration, map integration, and the motion-control bridge. The localization source and the obstacle source are selected independently, giving the four combinations below.

| Argument | Value | Behavior |
|---|---|---|
| `localization_source` | `open` (default) | Uses the external open-source localization chain `map → camera_init → body_zup`; odometry defaults to `/Odometry` |
| | `closed` | Uses the external closed-source localization chain `map → … → base_link`; odometry defaults to `/slam/lidar_odom` |
| `obstacle_source` | `perception` (default) | Consumes the FFS `/open_perception/occupancy_grid` and fuses it into the full base map using the latest TF |
| | `lidar` | Nav2 ObstacleLayer subscribes to PointCloud2 directly, marks obstacles, and clears them by ray casting |

Before launching navigation, start the chosen localization and the required perception nodes, and select a map that matches the localization. The localization system must provide the robot-to-map TF. With closed-source localization and FFS, the FFS grid frame must connect to `map` through TF, which usually means setting the perception fixed frame to `base_link`; open-source localization uses `body_zup`.

## Build and environment

See [Getting started](../../docs/en/getting-started.md) for container setup and builds. Follow the [runtime environment steps](../../docs/en/getting-started.md#5-load-and-check-the-runtime-environment) in each new container shell.

At startup the launch checks the version markers of the four C++ extension packages to confirm that predictive braking, arrival detection, and lifecycle RPC timeout recovery are loaded. The launch keeps the loaded SDK, DDS environment, and package precedence; you can also pass `dds_profile:=/path/to/profile.xml` to give the child nodes a DDS XML that matches the target robot.

Lifecycle requests wait up to 10 seconds by default. If a reply is lost, the manager confirms the target state through `get_state`, continues when the transition already completed, and never resends it blindly; an explicit rejection, a state mismatch, or an unconfirmable state stops startup with an error. Adjust `transition_timeout` (seconds), `state_query_timeout` (default 2 s), and `state_query_attempts` (default 3) under `lifecycle_manager.ros__parameters` in the parameter YAML. A successful lifecycle activation still requires verifying localization, map, and navigation inputs as described below.

## Launch combinations

See [Usage examples](../../docs/en/usage-examples.md) for the four localization and obstacle combinations, map selection, and launch arguments.

For stationary checks, pass `use_cmd_vel_bridge:=false` and do not send navigation goals. `register_input_source:=false` does not disable the bridge. Follow the [read-only checks](../../docs/en/usage-examples.md#6-read-only-checks) to inspect the map, localization, and obstacle data.

## Map input

The map interfaces follow the AimDK SLAM interface chapter; see the "SLAM" section of the [X2 AimDK site](https://x2-aimdk.agibot.com/). This package defines only the input methods below.

- File input: `map_path` points at a standard YAML, and image paths resolve relative to the YAML. Resolution and yaw are preserved, as is the YAML origin by default; rows are flipped from a top-row start to the ROS bottom-row start. Pass `map_origin_top_left:=true` only when you know the file uses a top-left origin.
- Service input: pass either `map_id` or `map_name`, which calls `/aimdk_5Fmsgs/srv/GetStoredMap` or `/aimdk_5Fmsgs/srv/GetStoredMapByName` respectively. If a by-name response has no valid grid, request GetStoredMap again with the returned `map_id`.
- Prefer `map_info + data` from the response and keep the service grid order without flipping again. The vendor map service's `map_info.origin` refers to the top-left pixel center, so before publishing, shift the map by `(height-1) × resolution` along negative Y, giving a ROS bottom-left origin; the shift rotates with the origin yaw. When the data is invalid, build the map from `occupancy_map_png + grid_map_info` in the response.
- The `map_path` in a service response is an internal robot path. This package does not read it and does not require access to the run account or the MapManagerModule directory.
- The PNG fallback uses the documented pixel-orientation conversion with `resolution=1/pixels_per_meter` and a base-map origin of `(-origin_u/resolution_pixels_per_meter, (origin_v-(height-1))/resolution_pixels_per_meter)`, flipping image rows. Configure the three-value BGR palettes with `static_map_bridge.png_free_bgr` and `png_obstacle_bgr` in the parameter file; unknown colors stay unknown instead of becoming free space.
- This package consumes occupancy grids. Navigation topology points, paths, and virtual-wall regions in the service response are not converted into navigation constraints automatically.

Nav2 and, if enabled, the MC velocity bridge start only after both a valid base map and a fresh `map → robot_base_frame` TF arrive. A service timeout or a map load failure terminates startup.

## Obstacle input

**perception**: local and global costmaps use only static and inflation layers and share the map published by the FFS fusion bridge. Known perception cells (`0` for free and `100` for occupied) override the base map, including static walls. Unknown cells neither override the map nor refresh observation memory. Only the area covered by the input grid is processed (its size comes from the message, not a fixed 8-by-8-meter area), and a full fused map is published when the result changes. Each cell returns to the base map 2 seconds after its last valid observation; continuous observations refresh memory. Defaults are a maximum grid age of 2 s, 2 s of memory, and a maximum age of 1 s for the latest TF. Without new perception, output falls back to the base map.


**lidar**: the FFS fusion bridge does not start, the static base map is published directly, and both local and global costmaps enable ObstacleLayer. The default cloud is `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud` (PointCloud2 with native frame `lidar_chest_front`); the topic name matches the AimDK HAL sensor documentation, see the [X2 AimDK site](https://x2-aimdk.agibot.com/). You can also attach an existing SLAM cloud with `lidar_topic:=...`.

Lidar marking reaches 4 m and ray clearing reaches 5 m; the static layer merges with Maximum, so clearing does not erase base-map walls. Marked lidar obstacles clear only after rays observe free space again. The lidar path skips FFS ground segmentation.

`lidar_min_height` / `lidar_max_height` clip height in the **costmap global map frame**. Defaults are `-0.85 / 0.5 m` for open-source localization and `-0.85 / 0.8 m` for closed-source. The defaults assume the floor sits near `map.z=-1 m`, and the closed-source range corresponds to roughly `0.15～1.8 m` above ground. They depend on the localization map's Z origin, so configure them explicitly when the map or mounting height changes; they are not a universal height-above-ground value, and the fixed thresholds do not identify sloped ground. The range applies to both the lidar observation source and the ObstacleLayer to prevent the layer's default lower bound from filtering negative-Z obstacles again.

## Steering and goal parameters

Navigation parameters live in `src/open_pnc_bringup/config/nav2.yaml`, and the map is selected through launch arguments.

- Goal tolerance is 0.35 m and 0.45 rad; replanning toward the same goal keeps the reached-position state and checks arrival before publishing a new velocity.
- Mid-path in-place alignment engages at 75°; `FollowPath.path_turn_exit_angle=0.349065850` leaves a 20° target residue, with 0.25 s of response margin and a braking estimate of 1.6 rad/s².
- After sending zero early, wait at least 0.3 s; control returns to path tracking only after the measured angular velocity stays below 0.12 rad/s for 0.2 s. If standstill cannot be confirmed within 2 s, report failure and keep braking through the retry.
- Spin also brakes early and confirms standstill, with a 1.0 rad/s² braking estimate and a 0.45 rad recovery tolerance.
- In-place speed ranges from 0.8 to 0.85 rad/s; turning while moving does not raise the minimum angular speed, and an explicit zero command goes out immediately.
- The open-source turn-rate reference frame is `camera_init`; closed-source defaults to `map` (the interface guarantees only `map` to `base_link`). If the platform provides a continuous odom frame, pass `turn_rate_frame:=odom` to reduce the effect of localization corrections on angular-velocity estimation. Feedback older than 0.3 s, abnormal jumps, or frozen feedback is rejected.

`20°` is a prediction margin, not a requirement to stop exactly at 20°. Braking estimates and response times still need confirmation against the real gait, ground, and logs. The log keywords are `PATH_TURN` and `SPIN_BRAKE`.

## Source layout

- `open_pnc_bringup/mode_config.py`: configuration generation and input validation for the four combinations.
- `static_map_bridge.py` / `stored_map_client.py` / `map_codec.py`: file and service map input.
- `ffs_map_bridge.py` / `grid_projection.py` / `tf_listener.py`: perception grid fusion and TF reception.
- `cmd_vel_bridge.py`: conversion from navigation velocity to MC commands, speed limiting, and stopping.
- [Override notes](nav2_overrides/README.md): four Nav2 extension packages, retaining upstream copyrights and the Apache-2.0 license.
