# open_pnc —— AgiBot X2 导航栈

**简体中文** | [English](README.md)

## 1. 功能说明

为灵犀 X2 提供导航能力，基于 ROS 2 Humble 和 Nav2：

- **路径规划**：全局路径规划与局部路径跟踪。
- **避障**：支持感知栅格或雷达点云两种方式。
- **定位**：可选开源或闭源定位方案。

启动与联调方式见[使用示例](docs/cn/usage-examples.md)。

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

需准备宿主机的 `/opt/ros/humble`、`/home/agi/aimdk/src/aimdk_msgs` 和可读的 `/home/agi/.aima/env/super_client.xml`。本地基础镜像 `localhost/agi/aimdk-dev:dev` 按官网「在容器中开发」章节准备。

## 5. 上游项目与改编说明

本模块基于 Nav2 构建，改动集中在到达判定、预测式旋转制动和生命周期 RPC 恢复。
完整清单与许可见[第三方组件声明](THIRD_PARTY_NOTICES-cn.md)。

| 上游项目 | 许可 | 在本模块中的位置 | 主要改编 |
| --- | --- | --- | --- |
| [Nav2](https://github.com/ros-navigation/navigation2)（Humble 1.1.18） | Apache-2.0 | `src/open_pnc_bringup/nav2_overrides/` 四个包；其余包构建时下载 | `nav2_controller` 保持同一目标 XY 到达状态并在发布速度前判定到达；`nav2_regulated_pure_pursuit_controller` 预测式停车与实测偏航收敛；`nav2_behaviors` 为 Spin 恢复加预测式停车；`nav2_lifecycle_manager` 加有限超时的服务发现与状态对账 |
| [BehaviorTree.CPP](https://github.com/BehaviorTree/BehaviorTree.CPP)（3.8.7） | Apache-2.0 | 构建时下载 | 原样使用，仅作为 Nav2 依赖 |
| AimDK SLAM（同仓库 `extra/slam`） | 见该模块许可 | 外部定位来源 | 本模块不包含其代码，仅消费其 `map → body_zup` TF 与地图文件 |

## 6. 文档

首次部署从上手指南开始，依次完成环境准备、镜像构建、容器启动和编译：

- [上手指南](docs/cn/getting-started.md) — 环境准备、容器构建、依赖下载源、编译验证
- [使用示例](docs/cn/usage-examples.md) — 四种启动组合、静态联调检查、启动参数
- [接口参考](docs/cn/interfaces.md) — 传感器、输入与输出接口
- [架构说明](docs/cn/architecture.md) — 模块边界与启停时序
- [常见问题](docs/cn/faq.md) — 构建、DDS、地图与导航排查

## 7. 许可证

本仓库原创代码与文档采用[木兰宽松许可证第 2 版](LICENSE)。
第三方组件（Nav2、BehaviorTree.CPP、ROS 2 等）适用各自的许可证，清单见[第三方组件声明](THIRD_PARTY_NOTICES-cn.md)。

各组件授权记录与公开前待确认事项见 [LICENSES-cn.md](LICENSES-cn.md)。该文件仍记录了未关闭的许可事项，
公开发布前需完成审核，本仓库当前不应被整体标记为 Apache-2.0、MIT 或“已完成开源合规”。
