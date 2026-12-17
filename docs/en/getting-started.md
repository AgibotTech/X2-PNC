# Getting started with open_pnc

[简体中文](../cn/getting-started.md) · [Repository home](../../README.md) · [Usage examples](usage-examples.md)

## Contents

1. [Prepare the environment](#1-prepare-the-environment)
2. [Create and enter the container](#2-create-and-enter-the-container)
3. [Dependencies and download sources](#3-dependencies-and-download-sources)
4. [Build the workspace](#4-build-the-workspace)
5. [Load and check the runtime environment](#5-load-and-check-the-runtime-environment)
6. [Next steps](#6-next-steps)

> **Safety:** disable the robot's native navigation, localization (SLAM), and perception, and switch to
> `Self_Navigation_SLAM` before use. See the [safety notice](../../README.md#3-safety-notice) for the full requirements.

## 1. Prepare the environment

Use rootless Podman as `agi` on the AgiBot X2 PC2 (ARM64). This module targets AimDK 1.2. Use robot firmware, an SDK, and a module revision from the same generation.

- Follow the “Develop in a Container” chapter of the [X2 AimDK site](https://x2-aimdk.agibot.com/) to prepare the local base image `localhost/agi/aimdk-dev:dev`.
- On the host, check for `/opt/ros/humble` (manufacturer ROS 2), `/home/agi/aimdk/src/aimdk_msgs` (the matching SDK), and a readable `/home/agi/.aima/env/super_client.xml` (manufacturer DDS profile). If the manufacturer ROS environment does not provide `aimdk_msgs`, follow the SDK documentation to build the matching SDK first. PnC does not build it for you.
- Put the repository in a directory writable by `agi`. Use a real path without symlinks, spaces, colons, or newlines. The container mounts it at the same path, so build outputs remain on the host. The first build needs access to the image's system dependencies and the pinned Nav2 and BehaviorTree.CPP sources if they are not already available.

## 2. Create and enter the container

Run these commands from the **PnC repository root on the PC2 host**. Change into the repository root first (the directory containing `container/`); otherwise the relative script paths will not resolve:

```bash
cd /home/agi/pnc   # replace with the path where you placed this repository
pwd                # confirm container/ exists in this directory
ls container/
```

After `pwd` matches and `container/` is present, continue. If copying the repository stripped the executable bits, first run `chmod +x tools/nav2/*.sh`.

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

**If the network times out, switch the download source yourself**; no mirror is configured here. A Git mirror can be
set with `GIT_CONFIG_*` environment variables:

```bash
GIT_CONFIG_COUNT=1 \
GIT_CONFIG_KEY_0=url.https://ghfast.top/https://github.com/.insteadOf \
GIT_CONFIG_VALUE_0=https://github.com/ \
bash container/build.sh
```

You can also pre-clone into `nav2_ws/src` on a networked machine; the script verifies the commit before reuse.

## 4. Build the workspace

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

## 6. Next steps

Go to the [usage examples](usage-examples.md) to select localization and obstacle sources and prepare the required map and upstream inputs.
