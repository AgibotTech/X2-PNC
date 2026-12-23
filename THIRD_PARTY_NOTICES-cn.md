# 第三方组件声明

**简体中文** | [English](THIRD_PARTY_NOTICES.md)

根目录 [LICENSE](LICENSE) 包含木兰宽松许可证第 2 版文本，但自研代码和文档的版权归属与对外授权范围仍待公司最终确认。不能据此推断整个仓库已获得统一授权；待办见 [LICENSES-cn.md](LICENSES-cn.md#分发与公开前待办)。

本文件列出随仓库包含的第三方源码和构建时下载的依赖。**不改变任何第三方许可，也不替代各组件目录内的 LICENSE 原文。**

## 1. 随仓库保存的第三方源码

| 组件 | 位置 | 许可 | 上游 |
| --- | --- | --- | --- |
| Nav2 `nav2_controller`（改造） | `src/open_pnc_bringup/nav2_overrides/nav2_controller/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_behaviors`（改造） | `src/open_pnc_bringup/nav2_overrides/nav2_behaviors/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_lifecycle_manager`（改造） | `src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| Nav2 `nav2_regulated_pure_pursuit_controller`（改造） | `src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |

四个包基于 Nav2 Humble **1.1.18**，改动内容见 [覆盖包说明](src/open_pnc_bringup/nav2_overrides/README-cn.md)：
到达判定、预测式旋转制动、生命周期 RPC 超时与状态对账。

## 2. 构建时下载的依赖（不随仓库分发）

`container/build.sh` 通过 `tools/nav2/nav2.py` 按固定提交克隆，由使用者自行取得：

| 组件 | 固定版本 / 提交 | 许可 | 上游 |
| --- | --- | --- | --- |
| navigation2 | `1.1.18` / `1c68c212db01f9f75fcb8263a0fbb5dfa711bdea` | Apache-2.0 | <https://github.com/ros-navigation/navigation2> |
| BehaviorTree.CPP | `3.8.7` / `669392a6fafd7ac2f47fad88f581c6913c47ae89` | Apache-2.0 | <https://github.com/BehaviorTree/BehaviorTree.CPP> |

系统依赖通过 `container/Containerfile` 的 apt 安装：Eigen3、nlohmann-json、OMPL、orocos-kdl、Boost、NumPy、PyYAML、OpenCV。
Ruckig 0.15.3 已包含在基础镜像中。

## 3. 运行环境

ROS 2 Humble、Ubuntu 系统库、AimDK SDK、基础镜像 `localhost/agi/aimdk-dev:dev`、外部定位与感知服务，
均由使用者从官方渠道取得并遵循各自条款；本仓库不重新授权、不随仓库分发。

## 4. 修改说明

对 Nav2 上游代码的改动均保留原始版权头与 Apache-2.0 LICENSE，改动集中在四个 `nav2_overrides` 包内，
不改动其他上游包。详细差异见各包 README 与 `open_pnc_revision.json`。
