# Getting started with open_pnc on X2

[简体中文](../cn/getting-started.md) · [Repository home](../../README.md) · [Usage examples](usage-examples.md)

## Contents

1. [Prepare the environment](#1-prepare-the-environment)
2. [Create and enter the container](#2-create-and-enter-the-container)
3. [Dependencies and download sources](#3-dependencies-and-download-sources)
4. [Build the workspace](#4-build-the-workspace)
5. [Load and check the runtime environment](#5-load-and-check-the-runtime-environment)
6. [First stationary integration check](#6-first-stationary-integration-check)

> **Safety:** Building and checking package paths do not start navigation. Before integrating on the robot, follow the [safety notice](../../README.md#3-safety-notice) and [integration prerequisites](usage-examples.md#1-prepare-for-integration-checks) to identify which programs to stop and which localization source to use. Keep native SLAM running when using native localization.

## 1. Prepare the environment

Use rootless Podman (containers run without root privileges) as `agi` on the AgiBot X2 PC2 (ARM64). This module targets AimDK 1.2; the robot firmware and SDK must match. This repository does not ship a standalone simulator or a ready-to-use map.

1. Follow “Develop in a Container” on the [X2 AimDK site](https://x2-aimdk.agibot.com/) to obtain manufacturer ROS 2 Humble, the matching SDK, the local base image `localhost/agi/aimdk-dev:dev`, and the manufacturer DDS profile (used for ROS 2 discovery and communication). They are not included here; if you cannot obtain them from the manufacturer, do not substitute distribution binaries. If manufacturer ROS does not provide `aimdk_msgs`, follow the vendor's instructions to build the matching SDK. PnC does not build it for you.
2. Put this repository in a directory writable by `agi`, using a real path without symlinks, spaces, colons, or newlines. The container mounts it at the same path, so build outputs remain on the host.
3. In **Bash on the PC2 host · any directory**, replace `PNC_ROOT` with your actual checkout path and run the checks below. The other two paths are the **fixed host mount sources** in `container/run.sh`, not environment-variable options read by that script:

   ```bash
   PNC_ROOT=/path/to/pnc
   SDK_HOST_ROOT=/home/agi/aimdk
   DDS_HOST_XML=/home/agi/.aima/env/super_client.xml
   cd "$PNC_ROOT" && test -d container && test -d /opt/ros/humble &&
     test -d "$SDK_HOST_ROOT/src/aimdk_msgs" && test -r "$DDS_HOST_XML" &&
     podman image exists localhost/agi/aimdk-dev:dev
   ```

   Continue only if the checks exit with status `0`. If the SDK or DDS file lives elsewhere, prepare the mount sources above using the vendor instructions first; setting `AIMDK_ROOT` or passing `dds_profile` alone does not mount host files.

## 2. Create and enter the container

Run from the **PC2 host · PnC repository root**. If copying the repository stripped the executable bits, first run `chmod +x tools/nav2/*.sh` from that directory.

```bash
bash container/build_image.sh
```

Build the image on first deployment or when image dependencies change. Skip this step if the required `localhost/agi/open-pnc:v1` image is already available. See [image build troubleshooting](faq.md#1-the-image-build-fails) if it fails.

```bash
bash container/run.sh && podman exec -it open-pnc bash
```

`run.sh` stops and replaces any existing container with the same name. If it has an active workload, make sure it can be interrupted first. To open another shell, run `podman exec -it open-pnc bash` from the host without recreating the container. The new shell starts in the PnC repository root.

## 3. Dependencies and download sources

The build needs network access:

- **apt system packages**: listed in [container/Containerfile](../../container/Containerfile); if they time out, edit `/etc/apt/sources.list` in the base image.
- **Nav2 and BehaviorTree.CPP**: cloned from GitHub at pinned commits by `tools/nav2/nav2.py` (see [nav2.repos](../../tools/nav2/nav2.repos)).

**If the network times out, handle the network access in your environment**; this repository does not configure a third-party mirror. On a networked machine, clone the sources from the official GitHub repositories listed in [nav2.repos](../../tools/nav2/nav2.repos) into `nav2_ws/src`; the script verifies the pinned commits before reuse.

## 4. Build the workspace

Run inside the **PnC container · repository root**:

```bash
test -r /etc/ros_dds_configuration.xml && bash container/build.sh
```

`run.sh` mounts the host's `super_client.xml` as `/etc/ros_dds_configuration.xml` and sets `FASTRTPS_DEFAULT_PROFILES_FILE`. If the file is missing or unreadable, resolve the [DDS profile issue](faq.md#2-the-dds-profile-is-missing-or-unreadable) first. The warning does not necessarily prevent the container from starting, but PnC requires an explicit, readable manufacturer profile. Without it, Nav2 artifact verification or environment setup fails; default discovery is not enough to complete deployment.

`build.sh` builds or reuses the source underlay with Nav2 1.1.18 and BehaviorTree.CPP 3.8.7, then builds four override packages and `open_pnc_bringup`. The manufacturer ROS Fast-CDR ABI is not compatible with distribution Nav2 binaries; do not substitute them for this underlay. A successful build ends with `Done. Load the environment with:`. Environment changes made by the build in its child process do not carry over to your shell.

## 5. Load and check the runtime environment

After a successful build, run the following from the repository root in **each new container Bash shell** before running an example. Use a Bash shell without `set -u` enabled.

```bash
export AIMDK_ROOT=/home/agi/aimdk
source tools/nav2/setup_nav2.bash &&
  source nav2_overrides_ws/install/local_setup.bash &&
  source install/local_setup.bash
```

The container already provides the default DDS path; do not set it again. `setup_nav2.bash` resets the ROS search paths and verifies the source underlay. If you rerun it, reload both overlays in the order shown. Do not launch navigation if any of these steps fails.

Check that ROS resolves the local packages without starting any nodes:

```bash
ros2 pkg prefix nav2_controller
ros2 pkg prefix open_pnc_bringup
```

The first should resolve under `nav2_overrides_ws/install`, and the second to the repository's `install` directory. This does not verify DDS communication or navigation on the robot. Run `exit` to leave the shell without stopping the container.

## 6. First stationary integration check

1. **Prepare the external inputs first.** This example selects `open` localization, a file map, and `lidar` obstacles; it does not need an FFS perception grid. Have the on-site operator start localization and the sensor using their own documentation. PnC does not ship these services or their maps. This repository does not verify how to obtain, install, or calibrate external SLAM or generate its maps. If you cannot get the inputs below, stop after the package-path checks in section 5.

   | Item | Check before launch |
   | --- | --- |
   | Localization | Fresh `map → body_zup` TF (coordinate transform) and odometry on the default `/Odometry` topic. |
   | `map_path` | 2D YAML and image for the map used by localization, both readable inside the container; do not use a `.db` file or a point cloud. |
   | `lidar_topic` | Fresh `sensor_msgs/msg/PointCloud2` data; the actual message frame must be transformable to `map`. The default is `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`; use this argument for another topic. |
   | `lidar_min_height` | Check the lower cloud height bound in `map`; default −0.85 m. |
   | `lidar_max_height` | Check the upper cloud height bound in `map`; default 0.5 m. Both defaults assume the floor is near `map.z=-1 m`; they are not heights above ground. |
   | `use_cmd_vel_bridge` | Keep at `false` for the stationary check; do not send navigation goals. |

2. **Start without connecting to motion control.** The on-site operator must follow the [safety notice](../../README.md#3-safety-notice) and confirm the robot is stationary, other sources cannot command motion, and the emergency stop is available. In the **PnC container · repository root**, with the environment from section 5 loaded, enter the actual map path from the localization export or the operator rather than assuming a fixed layout:

   ```bash
   read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
     test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
     ros2 launch open_pnc_bringup open_pnc.launch.py \
       localization_source:=open obstacle_source:=lidar \
       "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
   ```

3. **Observe and stop.** Once you see `Selected map and localization TF are ready` and `Managed nodes are active`, use the [read-only checks](usage-examples.md#6-read-only-checks) to inspect node state, map, and lidar data. Startup readiness does not confirm point cloud input. Press `Ctrl+C` in the launch terminal to stop this launch; exiting a container shell does not stop the container or its external services. These checks do not validate locomotion, obstacle avoidance, or goal arrival. See [Usage examples](usage-examples.md) to switch inputs.
