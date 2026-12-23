# open_pnc —— AgiBot X2 导航栈

**简体中文** | [English](README.md)

## 1. 项目简介

PnC 指规划与控制。本项目根据地图、机器人当前位置和目标点，为灵犀 X2 规划路线并跟踪路线。它可用感知模块输出的障碍物栅格或雷达点云作为障碍物输入，但不负责建图、定位或感知。

本项目复用 Nav2 的规划与跟踪功能，并针对 X2 调整了到达目标的判定、转向时的提前减速，以及导航服务未及时响应时的恢复流程。

**第一次使用：**从[上手指南](docs/cn/getting-started.md)开始，先在 X2 的 PC2 板卡上完成编译和包路径检查。这一步不会启动导航，也不能替代实机联调。

[![灵犀 X2 导航演示](docs/assets/demo-cover.png)](docs/assets/demo.mp4)

点击封面播放演示视频（约 40 秒，1280×720）：在实机上运行 PnC 导航栈。

## 2. 运行平台与版本

| 项目 | 要求 |
| --- | --- |
| 机器人 | 灵犀 X2，PC2（ARM64） |
| 版本 | 基于 **AimDK 1.2**，固件与 SDK 须同代 |
| 系统 | Ubuntu 22.04、ROS 2 Humble |
| 容器 | rootless Podman，需厂商 DDS 配置 |
| 账号 | `agi` |

## 3. 安全声明

**本模块是参考实现，按现状提供，不构成对导航安全性、避障有效性或定位精度的任何保证。**
使用者需自行完成场地评估、参数标定和运行验收，并自行承担使用本模块产生的一切后果。

使用前必须确认以下事项：

1. **关闭原生 PnC。** 原生导航由 `slam`、`map_manager`、`pnc`、`perception` 等多个程序组成，
   各自独立启停，只关闭与导航冲突的 `pnc` 即可，其余保持运行；搭配闭源定位时无需停用原生 `slam`。
2. **定位与感知不由本模块提供。** PnC 只做规划与跟踪，可用开源自建 SLAM 或机器人闭源定位；
   两者都不启动，需另起。
3. **运动风险。** 启动后 PnC 会通过运控速度桥向机器人发送速度。仅做静态联调时加
   `use_cmd_vel_bridge:=false` 且不发送导航目标；实机运行须由现场人员确认场地清空、无遥操冲突、
   硬件急停可用并全程可触达。
4. **急停优先。** 紧急情况一律优先使用硬件急停，本模块不提供软件急停替代方案。

PnC 不替代机器人原生的安全保护和避障机制，也不作为碰撞风险的唯一依据。接入运动控制前须在隔离环境充分验证。

## 4. 获取 SDK

SDK 与版本信息从灵犀 X2 官网获取：

<https://x2-aimdk.agibot.com/>

厂商 ROS 2、SDK、本地基础镜像及 DDS 配置均不随仓库提供。默认挂载路径和检查步骤见[准备环境](docs/cn/getting-started.md#1-准备环境)。仅凭本仓库不能完成实机导航。

## 5. 上游项目与改编说明

本模块基于 Nav2 构建，改动集中在到达判定、预测式旋转制动和生命周期 RPC 恢复。
完整清单与许可见[第三方组件声明](THIRD_PARTY_NOTICES-cn.md)。

| 上游项目 | 许可 | 在本模块中的位置 | 主要改编 |
| --- | --- | --- | --- |
| [Nav2](https://github.com/ros-navigation/navigation2)（Humble 1.1.18） | Apache-2.0 | `src/open_pnc_bringup/nav2_overrides/` 四个包；其余包构建时下载 | `nav2_controller` 保持同一目标 XY 到达状态并在发布速度前判定到达；`nav2_regulated_pure_pursuit_controller` 预测式停车与实测偏航收敛；`nav2_behaviors` 为 Spin 恢复加预测式停车；`nav2_lifecycle_manager` 加有限超时的服务发现与状态对账 |
| [BehaviorTree.CPP](https://github.com/BehaviorTree/BehaviorTree.CPP)（3.8.7） | Apache-2.0 | 构建时下载 | 原样使用，仅作为 Nav2 依赖 |
| AimDK SLAM（外部 AimDK SDK 的 `extra/slam`） | 见该模块许可 | 外部定位来源 | 本模块不包含其代码，仅消费其 `map → body_zup` TF 与地图文件 |

## 6. 文档

首次部署从上手指南开始，依次完成环境准备、镜像构建、容器启动和编译：

- [上手指南](docs/cn/getting-started.md) — 环境准备、容器构建、依赖下载源、编译验证
- [使用示例](docs/cn/usage-examples.md) — 四种启动组合、静态联调检查、启动参数
- [接口参考](docs/cn/interfaces.md) — 传感器、输入与输出接口
- [架构说明](docs/cn/architecture.md) — 模块边界与启停时序
- [常见问题](docs/cn/faq.md) — 构建、DDS、地图与导航排查

## 7. 许可证

根目录 [LICENSE](LICENSE) 包含木兰宽松许可证第 2 版文本，但自研代码和文档的版权归属及对外授权范围仍**待确认**。不能仅凭该文件推断整个仓库已经按木兰宽松许可证授权。

第三方组件（Nav2、BehaviorTree.CPP、ROS 2 等）适用各自的许可证，见[第三方组件声明](THIRD_PARTY_NOTICES-cn.md)。各组件的许可记录和待确认事项见 [LICENSES-cn.md](LICENSES-cn.md)。审核完成前，不应将整个仓库标为 Apache-2.0、MIT、木兰宽松许可证或“已完成开源合规”。
