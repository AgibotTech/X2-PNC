# open_pnc 上手指南

[English](../en/getting-started.md) · [仓库首页](../../README-cn.md) · [使用示例](usage-examples.md)

## 目录

1. [准备环境](#1-准备环境)
2. [创建并进入容器](#2-创建并进入容器)
3. [依赖与下载源](#3-依赖与下载源)
4. [构建工作区](#4-构建工作区)
5. [加载并检查运行环境](#5-加载并检查运行环境)
6. [首次静态联调](#6-首次静态联调)

> **安全提示：** 编译和包路径检查不启动导航。上机联调前，按[仓库首页的安全声明](../../README-cn.md#3-安全声明)和[联调准备](usage-examples.md#1-联调准备)确认需要停用的程序及定位来源；使用原生定位时不要关闭原生 SLAM。

## 1. 准备环境

在灵犀 X2 PC2（ARM64）上使用 `agi` 用户运行 rootless Podman（不以 root 身份运行容器）。本模块对应 AimDK 1.2，机器人固件和 SDK 须匹配。本仓库未提供独立仿真环境或可直接使用的地图。

1. 按 [X2 AimDK 官网](https://x2-aimdk.agibot.com/)「在容器中开发」章节准备厂商 ROS 2 Humble、匹配的 SDK、本地基础镜像 `localhost/agi/aimdk-dev:dev` 和厂商 DDS 配置（ROS 2 用它发现和连接节点）。这些资源不随仓库提供；无法从厂商取得时，不要用发行版二进制包替代。若厂商 ROS 未提供 `aimdk_msgs`，先按厂商文档编译匹配 SDK，PnC 不会替你编译。
2. 将仓库置于 `agi` 可写目录，使用不含空格、冒号或换行且不经过符号链接的实际路径。容器以同一路径挂载仓库，编译产物保留在宿主机。
3. 在 **PC2 宿主机 Bash · 任意目录**执行。`PNC_ROOT` 替换为本仓库实际路径；其余两项是 `container/run.sh` 的**固定宿主机挂载来源**，不是脚本的环境变量选项：

   ```bash
   PNC_ROOT=/path/to/pnc
   SDK_HOST_ROOT=/home/agi/aimdk
   DDS_HOST_XML=/home/agi/.aima/env/super_client.xml
   cd "$PNC_ROOT" && test -d container && test -d /opt/ros/humble &&
     test -d "$SDK_HOST_ROOT/src/aimdk_msgs" && test -r "$DDS_HOST_XML" &&
     podman image exists localhost/agi/aimdk-dev:dev
   ```

   命令无报错且退出码为 `0` 才继续。如果 SDK 或 DDS 文件在别处，先按厂商文档准备上述挂载来源；仅设置 `AIMDK_ROOT` 或 `dds_profile` 不会挂载任意宿主机文件。

## 2. 创建并进入容器

在 **PC2 宿主机 · PnC 仓库根目录**执行。若复制代码时丢失了执行权限，先在同一目录运行 `chmod +x tools/nav2/*.sh`。

```bash
bash container/build_image.sh
```

首次部署或镜像依赖变更时需要构建；若已有当前所需的 `localhost/agi/open-pnc:v1` 镜像，可跳过。构建报错时见 [镜像构建排障](faq.md#1-镜像构建失败)。

```bash
bash container/run.sh && podman exec -it open-pnc bash
```

`run.sh` 会停止并替换同名容器；若该容器已有任务在运行，先确认可以中断。只需新开终端时，在宿主机直接执行 `podman exec -it open-pnc bash`，不用重建容器。新 shell 的工作目录是 PnC 仓库根目录。

## 3. 依赖与下载源

构建需要联网：

- **apt 系统包**：清单在 [container/Containerfile](../../container/Containerfile)，超时请改基础镜像的 `/etc/apt/sources.list`。
- **Nav2 与 BehaviorTree.CPP**：由 `tools/nav2/nav2.py` 按固定提交从 GitHub 克隆（清单见 [nav2.repos](../../tools/nav2/nav2.repos)）。

**网络超时请自行处理网络环境**，仓库不内置第三方镜像站。可以在有网机器上按 [nav2.repos](../../tools/nav2/nav2.repos) 预先从官方 GitHub 克隆到 `nav2_ws/src`，脚本会校验提交后复用。

## 4. 构建工作区

在 **PnC 容器 · 仓库根目录**执行：

```bash
test -r /etc/ros_dds_configuration.xml && bash container/build.sh
```

`run.sh` 会把宿主机的 `super_client.xml` 挂载为 `/etc/ros_dds_configuration.xml`，并设置 `FASTRTPS_DEFAULT_PROFILES_FILE`。如果文件不存在或不可读，先处理 [DDS 配置问题](faq.md#2-dds-配置缺失或不可读)：启动容器时的告警不一定阻止容器启动，但 PnC 会要求显式、可读的厂商配置；缺失时会阻断 Nav2 产物校验或环境加载，不能靠默认发现完成部署。

`build.sh` 构建或复用 Nav2 1.1.18 和 BehaviorTree.CPP 3.8.7 的源码底层，再编译 4 个覆盖包和 `open_pnc_bringup`。厂商 ROS 的 Fast-CDR ABI 不兼容发行版的 Nav2 二进制包，不要用它们替换源码底层。编译脚本成功时末尾会打印 `Done. Load the environment with:`；它在子进程中加载的环境不会留在当前 shell。

## 5. 加载并检查运行环境

编译成功后，在仓库根目录下的**每个容器 Bash** 中执行以下命令，再运行示例。使用未开启 `set -u` 的 Bash。

```bash
export AIMDK_ROOT=/home/agi/aimdk
source tools/nav2/setup_nav2.bash &&
  source nav2_overrides_ws/install/local_setup.bash &&
  source install/local_setup.bash
```

默认 DDS 路径已由容器传入，不必重新设置。`setup_nav2.bash` 会重置 ROS 搜索路径并校验源码底层；若重新加载它，需按上述顺序重载两个覆盖层。任一步加载失败都不要继续启动导航。

可用以下命令检查本地包解析，不启动节点：

```bash
ros2 pkg prefix nav2_controller
ros2 pkg prefix open_pnc_bringup
```

前者应指向 `nav2_overrides_ws/install` 下的安装路径，后者应指向仓库的 `install`。这不代表 DDS 通信或导航已实机验证。输入 `exit` 可退出 shell，容器仍保持运行。

## 6. 首次静态联调

1. **先准备外部输入。** 本示例选 `open` 定位、文件地图和 `lidar` 障碍物输入，不需要 FFS 感知栅格。由现场人员按对应模块的文档启动定位和传感器；PnC 不提供这些服务或配套地图。仓库未验证外部 SLAM 的获取、安装、标定或地图生成流程；不能取得以下输入时，请停在第 5 节的包路径检查。

   | 项目 | 启动前核对 |
   | --- | --- |
   | 定位 | 新鲜的 `map → body_zup` TF（坐标系变换），以及默认 `/Odometry` 里程计输入。 |
   | `map_path` | 定位所用地图对应的二维 YAML 文件及其图像，两者在容器内可读；不使用 `.db` 或点云文件。 |
   | `lidar_topic` | 有新鲜 `sensor_msgs/msg/PointCloud2` 数据，实际消息帧可变换到 `map`。默认 `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`；其他话题通过该参数指定。 |
   | `lidar_min_height` | 核对 `map` 坐标下的最低点云高度，默认 −0.85 m。 |
   | `lidar_max_height` | 核对 `map` 坐标下的最高点云高度，默认 0.5 m。两项默认值假设地面约在 `map.z=-1 m`，不是离地高度。 |
   | `use_cmd_vel_bridge` | 静态联调固定为 `false`；不发送导航目标。 |

2. **启动但不连接运控。** 现场人员先按[安全声明](../../README-cn.md#3-安全声明)确认机器人静止、没有其他运动来源和急停可用；在加载好第 5 节环境的 **PnC 容器 · 仓库根目录**，输入实际地图路径。路径应来自定位模块的导出或现场人员，不按固定目录猜测：

   ```bash
   read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
     test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
     ros2 launch open_pnc_bringup open_pnc.launch.py \
       localization_source:=open obstacle_source:=lidar \
       "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
   ```

3. **观察并结束。** 出现 `Selected map and localization TF are ready` 和 `Managed nodes are active` 后，按[只读检查](usage-examples.md#6-只读检查)核对节点状态、地图和雷达数据；启动就绪不代表点云已接通。完成后在启动终端按 `Ctrl+C` 停止本次启动；退出容器 shell 不会停止容器或外部服务。不得将这些检查当作实机走行、避障或到点验收。切换其他输入组合见[使用示例](usage-examples.md)。
