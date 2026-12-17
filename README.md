# open_pnc — AgiBot X2 Navigation Stack

**English** | [简体中文](README-cn.md)

## 1. What it does

Navigation for the AgiBot X2, built on ROS 2 Humble and Nav2:

- **Path planning**: global planning and local path tracking.
- **Obstacle avoidance**: either perception grids or lidar point clouds.
- **Localization**: open-source or closed-source options.

See [Usage examples](docs/en/usage-examples.md) for how to launch and run integration checks.

[![Lingxi X2 navigation demo](docs/assets/demo-cover.png)](docs/assets/demo.mp4)

Click the cover to play the demo video (about 40 seconds, 1280×720): the PnC navigation stack running on the robot.

## 2. Platform and versions

| Item | Requirement |
| --- | --- |
| Robot | AgiBot X2, PC2 (ARM64) |
| Version | Based on **AimDK 1.2**; firmware and SDK must match |
| System | Ubuntu 22.04, ROS 2 Humble |
| Container | Rootless Podman with the vendor DDS configuration |
| Account | `agi` |

## 3. Safety notice

**This module is a reference implementation provided as is. It makes no guarantee about navigation safety,
obstacle-avoidance effectiveness, or localization accuracy.** Users must perform their own site assessment,
calibration, and acceptance testing, and bear all consequences of using this module.

Confirm the following before use:

1. **Disable the native PnC.** Native navigation is a group of programs (`slam`, `map_manager`, `pnc`,
   `perception`), each started and stopped independently. Stop only the `pnc` program that conflicts with
   navigation and leave the rest running; closed-source localization needs no change to the native `slam`.
2. **Localization and perception are not provided here.** PnC only plans and tracks. It works with an
   open-source SLAM you run yourself or with the robot's closed-source localization; it starts neither.
3. **Motion risk.** Once started, PnC sends velocity through the motion-control bridge. For static integration checks,
   append `use_cmd_vel_bridge:=false` and do not send navigation goals. On hardware, the on-site operator must confirm
   that the area is clear, that no teleoperation is conflicting, and that the hardware emergency stop is reachable.
4. **Emergency stop first.** Always use the hardware emergency stop in an emergency. This module provides no software
   substitute for it.

PnC does not replace the robot's native safety protection or obstacle avoidance, and must not be the sole basis for
collision risk. Validate thoroughly in an isolated environment before connecting it to motion control.

## 4. Get the SDK

Download the SDK and version information from the AgiBot X2 site:

<https://x2-aimdk.agibot.com/>

Prepare `/opt/ros/humble`, `/home/agi/aimdk/src/aimdk_msgs`, and a readable `/home/agi/.aima/env/super_client.xml` on the host. Follow the "develop in a container" section of the site to prepare the local base image `localhost/agi/aimdk-dev:dev`.

## 5. Upstream projects and modifications

This module is built on Nav2. Changes focus on arrival detection, predictive rotation braking, and lifecycle RPC
recovery. The full list and licenses are in [Third-party notices](THIRD_PARTY_NOTICES.md).

| Upstream | License | Location in this module | Main modifications |
| --- | --- | --- | --- |
| [Nav2](https://github.com/ros-navigation/navigation2) (Humble 1.1.18) | Apache-2.0 | four packages under `src/open_pnc_bringup/nav2_overrides/`; other packages downloaded at build time | `nav2_controller` preserves same-goal XY arrival state and checks arrival before publishing velocity; `nav2_regulated_pure_pursuit_controller` adds predictive stopping and measured-yaw settling; `nav2_behaviors` adds predictive stopping for Spin recovery; `nav2_lifecycle_manager` adds bounded service discovery and state reconciliation |
| [BehaviorTree.CPP](https://github.com/BehaviorTree/BehaviorTree.CPP) (3.8.7) | Apache-2.0 | downloaded at build time | Used unchanged as a Nav2 dependency |
| AimDK SLAM (same repository, `extra/slam`) | see that module | external localization source | This module ships none of its code; it only consumes its `map → body_zup` TF and map files |

## 6. Documentation

For a first deployment, start with Getting started and complete the environment setup, image build, container start, and build:

- [Getting started](docs/en/getting-started.md) — Environment, container build, dependency sources, and verification
- [Usage examples](docs/en/usage-examples.md) — Four launch combinations, stationary checks, and launch arguments
- [Interfaces](docs/en/interfaces.md) — Sensors, inputs, and outputs
- [Architecture](docs/en/architecture.md) — Module boundaries and the start-to-stop sequence
- [FAQ](docs/en/faq.md) — Build, DDS, maps, and navigation troubleshooting

## 7. Licenses

Original code and documentation in this repository are licensed under [Mulan PSL v2](LICENSE).
Third-party components (Nav2, BehaviorTree.CPP, ROS 2, and others) follow their own licenses; see
[Third-party notices](THIRD_PARTY_NOTICES.md).

Component license records and open items are in [LICENSES.md](LICENSES.md). That file still records unresolved
license items; the release review is not complete, and this repository must not be labeled as a whole under
Apache-2.0, MIT, or "open-source compliant".
