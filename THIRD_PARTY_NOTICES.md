# Third-party notices

**English** | [简体中文](THIRD_PARTY_NOTICES-cn.md)

The root [LICENSE](LICENSE) contains Mulan PSL v2 text, but the copyright ownership and external authorization scope of the original code and documentation are still pending confirmation. Do not infer a repository-wide grant from that file; see
[LICENSES.md](LICENSES.md#distribution-and-pre-publication-checklist).

This file lists third-party source shipped with the repository and dependencies downloaded at build time.
**It does not change any third-party license and does not replace the LICENSE texts in each component directory.**

## 1. Third-party source shipped with the repository

| Component | Location | License | Upstream |
| --- | --- | --- | --- |
| Nav2 `nav2_controller` (modified) | `src/open_pnc_bringup/nav2_overrides/nav2_controller/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_behaviors` (modified) | `src/open_pnc_bringup/nav2_overrides/nav2_behaviors/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_lifecycle_manager` (modified) | `src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_regulated_pure_pursuit_controller` (modified) | `src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |

The four packages are based on Nav2 Humble **1.1.18**. Changes are described in the
[override notes](src/open_pnc_bringup/nav2_overrides/README.md): arrival detection, predictive rotation braking,
and lifecycle RPC timeouts with state reconciliation.

## 2. Dependencies downloaded at build time (not shipped)

`container/build.sh` uses `tools/nav2/nav2.py` to clone the pinned commits. Users obtain them separately:

| Component | Pinned version / commit | License | Upstream |
| --- | --- | --- | --- |
| navigation2 | `1.1.18` / `1c68c212db01f9f75fcb8263a0fbb5dfa711bdea` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| BehaviorTree.CPP | `3.8.7` / `669392a6fafd7ac2f47fad88f581c6913c47ae89` | Apache-2.0 | <https://github.com/BehaviorTree/BehaviorTree.CPP> |

System dependencies are installed via apt in `container/Containerfile`: Eigen3, nlohmann-json, OMPL, orocos-kdl,
Boost, NumPy, PyYAML, and OpenCV. Ruckig 0.15.3 is already present in the base image.

## 3. Runtime environment

ROS 2 Humble, Ubuntu system libraries, the AimDK SDK, the `localhost/agi/aimdk-dev:dev` base image, and external
localization and perception services are obtained by the user from official channels and follow their own terms.
This repository does not relicense or redistribute them.

## 4. Modification notes

Changes to Nav2 upstream code keep the original copyright headers and the Apache-2.0 LICENSE. All changes are
confined to the four `nav2_overrides` packages; no other upstream package is modified. See each package README and
`open_pnc_revision.json` for details.
