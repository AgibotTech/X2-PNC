# open_pnc 上手指南

[English](../en/getting-started.md) · [仓库首页](../../README-cn.md) · [使用示例](usage-examples.md)

## 目录

1. [准备环境](#1-准备环境)
2. [创建并进入容器](#2-创建并进入容器)
3. [依赖与下载源](#3-依赖与下载源)
4. [构建工作区](#4-构建工作区)
5. [加载并检查运行环境](#5-加载并检查运行环境)
6. [下一步](#6-下一步)

> **安全提示：** 使用前必须关闭机器人原生导航、定位（SLAM）与感知并切到 `Self_Navigation_SLAM`。
> 完整要求见[仓库首页的安全声明](../../README-cn.md#3-安全声明)。

## 1. 准备环境

在 AgiBot X2 PC2（ARM64）上使用 `agi` 用户运行 rootless Podman。本模块对应 AimDK 1.2，机器人固件、SDK 和本模块应使用同一代版本。

- 按 [X2 AimDK 官网](https://x2-aimdk.agibot.com/)的「在容器中开发」章节准备本地基础镜像 `localhost/agi/aimdk-dev:dev`。
- 确认宿主机有 `/opt/ros/humble`（厂商 ROS 2）、`/home/agi/aimdk/src/aimdk_msgs`（匹配的 SDK）和可读的 `/home/agi/.aima/env/super_client.xml`（厂商 DDS 配置）。若厂商 ROS 环境未提供 `aimdk_msgs`，请先按 SDK 文档编译匹配的 SDK，PnC 不会替你编译它。
- 将仓库放在 `agi` 可写的目录下，使用不含空格、冒号或换行、且不经过符号链接的实际路径。容器按同一路径挂载仓库，编译产物保留在宿主机。首次构建需要能够获取镜像列出的系统依赖，以及锁定的 Nav2 和 BehaviorTree.CPP 源码（若尚未准备）。

## 2. 创建并进入容器

从 **PC2 宿主机上的 PnC 仓库根目录**执行。先进入仓库根目录（即包含 `container/` 的目录），否则相对路径找不到脚本：

```bash
cd /home/agi/pnc   # 换成你实际放置本仓库的路径
pwd                # 确认当前目录下有 container/
ls container/
```

确认 `pwd` 与 `container/` 存在后再继续。若复制代码时丢失了脚本执行权限，先执行 `chmod +x tools/nav2/*.sh`。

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

**网络超时请自行更换下载源**，仓库不内置镜像站。Git 镜像可通过 `GIT_CONFIG_*` 环境变量指定：

```bash
GIT_CONFIG_COUNT=1 \
GIT_CONFIG_KEY_0=url.https://ghfast.top/https://github.com/.insteadOf \
GIT_CONFIG_VALUE_0=https://github.com/ \
bash container/build.sh
```

也可在有网机器上预先克隆到 `nav2_ws/src`，脚本会校验提交后复用。

## 4. 构建工作区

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

## 6. 下一步

转到[使用示例](usage-examples.md)，选择定位与障碍物来源，并按示例准备地图及上游输入。
