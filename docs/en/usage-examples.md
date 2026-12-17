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

Follow [Getting started](getting-started.md) to deploy and build first. The PnC container does not load the workspace environment automatically, so load it once in every new terminal; otherwise `ros2 launch open_pnc_bringup` cannot find the packages in this repository.

```bash
cd /home/agi/pnc   # replace with the path where you placed this repository
pwd                # confirm the directory contains container/
export AIMDK_ROOT=/home/agi/aimdk
source tools/nav2/setup_nav2.bash &&
  source nav2_overrides_ws/install/local_setup.bash &&
  source install/local_setup.bash
```

`setup_nav2.bash` verifies the Nav2 source underlay and the DDS profile; do not continue if any step fails. Localization and perception run externally; PnC does not start them. All four commands start the PnC velocity bridge by default.

**For static integration checks with the robot stationary**, append `use_cmd_vel_bridge:=false` to the chosen launch command to disable this launch’s velocity forwarding to motion control. Avoid sending navigation goals and verify that no other node is sending commands to motion control.

- **File map:** Use the 2D YAML and its referenced image for the map used by localization. Both must be readable inside the PnC container. The example path `/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml` assumes the SLAM repository is at `/home/agi/aimdk/extra/slam`, the mapping database is `rtabmap_maps/site.db`, and the grid output path was not overridden. Replace the path and filename as needed. Do not pass a `.db` or PCD file.
- **Service map:** Use AimDK SLAM's `GetStoredMapNames` to look up saved maps. `map_id` or `map_name` must identify the map currently used by external localization; replace `1234567890` and `site` with the actual values. These launch arguments do not change the localization map.

## 2. Open-source localization with a perception occupancy grid

Localization must provide a fresh `map → body_zup` TF. The perception grid's actual `header.frame_id` must also connect to `map`. If perception publishes the grid in `base_link`, the `map → base_link` TF chain must also be available.

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=open obstacle_source:=perception \
  map_path:=/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml
```

## 3. Open-source localization with lidar point clouds

Use the same `map → body_zup` TF and file map. Nav2 consumes the chest lidar cloud directly, so this mode needs only the lidar cloud for live obstacle input. The actual cloud frame must be transformable to `map`.

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=open obstacle_source:=lidar \
  map_path:=/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml
```

## 4. Closed-source localization with a perception occupancy grid

Localization must provide a fresh `map → base_link` TF. This example fetches a service map by ID. If the upstream perception system publishes the grid in `base_link`, the same TF chain lets PnC project it into `map`.

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=closed obstacle_source:=perception \
  map_id:=1234567890
```

## 5. Closed-source localization with lidar point clouds

Localization must provide a fresh `map → base_link` TF, and the cloud frame must still be transformable to `map`. This example fetches a map by name. If the name contains spaces, quote the entire `map_name:=...` argument.

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=closed obstacle_source:=lidar \
  map_name:=site
```

## 6. Read-only checks

1. `Selected map and localization TF are ready` confirms that the base map and localization TF passed the startup check. It does not confirm that perception grid or lidar data is available. On timeout, check the map path or service first, then the timestamp of the TF to the selected robot base frame.
2. After `Managed nodes are active` appears, load the same environment in another terminal and use `ros2 lifecycle get /controller_server` to check for `active`. Check `/planner_server`, `/behavior_server`, and `/bt_navigator` the same way. For static integration checks, use `ros2 node list` to confirm that `/cmd_vel_bridge` is absent.
3. In RViz, set the fixed frame to `map`. View `/open_pnc/static_map` and the local and global costmaps, and check that the base map aligns with localization. In perception mode, check for fresh grid data and a valid TF chain. In lidar mode, check the cloud, TF, and height bounds in `map`. Press `Ctrl+C` in the launch terminal when finished.

These checks cover inputs and node state, not physical locomotion, obstacle avoidance, or goal arrival.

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
