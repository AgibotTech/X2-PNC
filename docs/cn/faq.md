# open_pnc 常见问题

[English](../en/faq.md) · [仓库首页](../../README-cn.md) · [上手指南](getting-started.md)

## 目录

1. [镜像构建失败](#1-镜像构建失败)
2. [DDS 配置缺失或不可读](#2-dds-配置缺失或不可读)
3. [找不到 SDK 或 aimdk_msgs](#3-找不到-sdk-或-aimdk_msgs)
4. [Nav2 构建目录已存在或产物校验失败](#4-nav2-构建目录已存在或产物校验失败)
5. [加载环境时报未绑定变量或包解析到错误路径](#5-加载环境时报未绑定变量或包解析到错误路径)

## 1. 镜像构建失败

- **找不到基础镜像**：用 `agi` 在 PC2 宿主机上执行 `podman image exists localhost/agi/aimdk-dev:dev`，并检查退出状态。构建脚本使用 `--pull=never`，不会自动拉取基础镜像。
- **出现 `runc create failed: invalid mount ... filesystem-specific options`**：旧版 rootless Podman/runc 环境遇到这类挂载错误时，可在宿主机仓库根目录尝试 `BUILDAH_ISOLATION=chroot bash container/build_image.sh`。这只改变本次构建的隔离方式。
- **编译报 `...numpy/core/include` 不存在**：厂商 ROS 的 CMake 配置使用的 NumPy 路径与 apt 安装位置不同；当前 `Containerfile` 已建立软链接并检查目标目录。确认使用的是用当前 `Containerfile` 构建的镜像；若是旧镜像，重建镜像并重新创建容器。

## 2. DDS 配置缺失或不可读

`run.sh` 出现 `DDS discovery uses defaults` 时，容器可能照常启动。脚本在标准配置不可读时只尝试传递宿主机已有的 `FASTRTPS_DEFAULT_PROFILES_FILE` 值，不会额外挂载该值指向的文件。如果容器内没有显式、可读的厂商 DDS 配置，首次构建可能已完成编译、却在校验时失败；复用已有底层时，则会在加载环境时失败。

先在 PC2 宿主机检查 `/home/agi/.aima/env/super_client.xml` 是否存在且对 `agi` 可读。补齐匹配的厂商配置后重新创建容器，再在容器内确认 `/etc/ros_dds_configuration.xml` 可读、`FASTRTPS_DEFAULT_PROFILES_FILE` 指向它。若看到 `Nav2: unreadable DDS profile`，还应检查报错中的配置路径是否真能在容器内读取：脚本会检查 `FASTRTPS_DEFAULT_PROFILES_FILE` 和 `FASTDDS_DEFAULT_PROFILES_FILE` 中每个非空值，仅传入宿主机路径并不会挂载文件。

## 3. 找不到 SDK 或 aimdk_msgs

`Nav2: AIMDK_ROOT is not an SDK root` 表示该路径下缺少 `src/aimdk_msgs`。确认容器内能看到 `/home/agi/aimdk/src/aimdk_msgs`；`run.sh` 只会挂载宿主机上存在的目录。`build.sh` 把 `AIMDK_ROOT` 默认设为 `/home/agi/aimdk`，但在当前 shell 中运行项目仍要按[环境加载步骤](getting-started.md#5-加载并检查运行环境)操作。`standalone PnC: export AIMDK_ROOT first` 出现在直接执行环境脚本时的用法提示里，不是 SDK 缺失的诊断结果。

如果源码可见但仍找不到 `aimdk_msgs`，检查匹配的 SDK 是否已编译并生成 `/home/agi/aimdk/install/local_setup.bash`，以及加载环境后 `ros2 pkg prefix aimdk_msgs` 是否能解析该包。PnC 的编译脚本不会替你编译 SDK。

## 4. Nav2 构建目录已存在或产物校验失败

`build.sh` 检测到可读的 `nav2_ws/install/local_setup.bash` 时会尝试复用现有底层，但仍须通过校验。若缺少该文件而重建时遇到 `Refusing existing .../nav2_ws/build`（也可能是 `log` 或 `install`），说明存在旧产物或中断后留下的目录，不代表已经构建成功。

先检查 `nav2_ws/log` 和失败信息。若仅是 DDS 配置问题，先修正配置再试，不要清理产物；固件指纹不符、校验和不符等问题则需要排查产物和当前环境。确认确实要重编后，备份日志和需要保留的产物，再将确认可替换的 `nav2_ws/build`、`nav2_ws/install` 和 `nav2_ws/log` 移出构建路径；保留 `nav2_ws/src`。不要用 apt 的 Nav2 二进制包绕过检查，它们不匹配厂商 Fast-CDR ABI，也不包含本项目的覆盖包。

## 5. 加载环境时报未绑定变量或包解析到错误路径

- **`AMENT_TRACE_SETUP_FILES: unbound variable`**：ROS 2 的 setup 脚本不适用于开启了 `set -u` 的 shell。使用未开启该选项的容器 Bash，再按[环境加载步骤](getting-started.md#5-加载并检查运行环境)操作；`build.sh` 内部已处理。
- **`Package fallback/overlay override forbidden` 或包路径不符**：在新开的容器 Bash 中按上手指南加载环境，不要混用其他 ROS 或 Nav2 工作区。重新加载 Nav2 底层会清除之前的覆盖层搜索路径，需要按顺序重载覆盖层和 PnC 工作区。用上手指南中的包路径检查确认实际解析结果。
