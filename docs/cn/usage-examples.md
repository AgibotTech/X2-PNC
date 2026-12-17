# open_pnc 使用示例

[English](../en/usage-examples.md) · [仓库首页](../../README-cn.md) · [接口参考](interfaces.md)

## 目录

1. [联调准备](#1-联调准备)
2. [开源定位与 感知栅格](#2-开源定位与-感知栅格)
3. [开源定位与雷达点云](#3-开源定位与雷达点云)
4. [闭源定位与 感知栅格](#4-闭源定位与-感知栅格)
5. [闭源定位与雷达点云](#5-闭源定位与雷达点云)
6. [只读检查](#6-只读检查)
7. [启动参数](#7-启动参数)

## 1. 联调准备

先按[上手指南](getting-started.md)完成容器部署和构建。PnC 容器不会自动加载工作区环境，每个新终端都要手动加载一次，否则 `ros2 launch open_pnc_bringup` 找不到本仓库的包。

```bash
cd /home/agi/pnc   # 换成你实际放置本仓库的路径
pwd                # 确认当前目录下有 container/
export AIMDK_ROOT=/home/agi/aimdk
source tools/nav2/setup_nav2.bash &&
  source nav2_overrides_ws/install/local_setup.bash &&
  source install/local_setup.bash
```

`setup_nav2.bash` 会校验 Nav2 源码底层和 DDS 配置，任一步失败都不要继续。定位和感知由外部提供，PnC 不会启动它们。四组命令默认启动 PnC 运控速度桥。

**仅做静态联调、希望机器人保持静止时**，在所选启动命令末尾加上 `use_cmd_vel_bridge:=false`，关闭本次启动的运控速度转发。请勿发送导航目标，并确认没有其他节点向运控发送运动指令。

- **文件地图**：用与当前定位地图一致的二维 YAML 和它引用的图像，两者都必须在 PnC 容器内可读。例中 `/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml` 对应 SLAM 仓位于 `/home/agi/aimdk/extra/slam`、建图数据库为 `rtabmap_maps/site.db` 且未覆盖栅格保存路径的布局；按实际路径和文件名替换。不要传 `.db` 或 PCD。
- **服务地图**：通过 AimDK SLAM 的 `GetStoredMapNames` 查询已保存地图。`map_id` 或 `map_name` 必须与外部定位当前使用的地图对应；示例中的 `1234567890` 和 `site` 均须按现场值替换。启动参数不会切换定位的地图。

## 2. 开源定位与 感知栅格

定位应提供新鲜的 `map → body_zup` TF。感知栅格的实际 `header.frame_id` 也要能连接到 `map`；如果感知发布 `base_link` 栅格，需同时具备 `map → base_link` 的 TF 链。

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=open obstacle_source:=perception \
  map_path:=/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml
```

## 3. 开源定位与雷达点云

同样使用 `map → body_zup` TF 和文件地图。Nav2 直接消费胸前雷达点云，无需提供感知栅格；点云的实际坐标帧必须能通过 TF 转换到 `map`。

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=open obstacle_source:=lidar \
  map_path:=/home/agi/aimdk/extra/slam/rtabmap_maps/map2d/site.yaml
```

## 4. 闭源定位与 感知栅格

定位应提供新鲜的 `map → base_link` TF。此示例按 ID 读取服务地图；若上游在 `base_link` 发布栅格，可使用同一 TF 链投影到 `map`。

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=closed obstacle_source:=perception \
  map_id:=1234567890
```

## 5. 闭源定位与雷达点云

定位应提供新鲜的 `map → base_link` TF，点云坐标帧仍须可转换到 `map`。此示例按名称取图；地图名称包含空格时，给整个 `map_name:=...` 参数加引号。

```bash
ros2 launch open_pnc_bringup open_pnc.launch.py \
  localization_source:=closed obstacle_source:=lidar \
  map_name:=site
```

## 6. 只读检查

1. 看到 `Selected map and localization TF are ready`，表示底图和定位 TF 已通过启动门控，不代表 感知栅格或雷达数据已接通。若超时，先查地图路径或服务，再查对应基座 TF 的时间戳。
2. 看到 `Managed nodes are active` 后，在加载同一环境的另一终端用 `ros2 lifecycle get /controller_server` 检查状态是否为 `active`，同样检查 `/planner_server`、`/behavior_server` 和 `/bt_navigator`。静态联调时，用 `ros2 node list` 确认没有 `/cmd_vel_bridge`。
3. 在 RViz 将固定帧设为 `map`，查看 `/open_pnc/static_map` 和局部、全局代价地图，确认底图与定位对齐。感知栅格模式检查栅格话题是否有新数据及 TF 是否可达；雷达模式检查点云、TF 和 `map` 坐标下的高度范围。完成后在启动终端按 `Ctrl+C`。

这些检查仅用于核对输入和节点状态，不验证实际走行、避障或到点效果。

## 7. 启动参数

下表列出 `open_pnc.launch.py` 的全部启动参数；「空」表示未传参数时的空字符串默认值。

| 参数 | 默认值 | 用途 |
| --- | --- | --- |
| `localization_source` | `open` | 外部定位：`open` 或 `closed` |
| `obstacle_source` | `perception` | 障碍物来源：`perception` 或 `lidar` |
| `map_source` | `auto` | 自动按定位选择取图方式（`open` → `file`，`closed` → `service`）；也可显式设为 `file` 或 `service`，不改变定位 |
| `map_path` | 空 | `file` 必填：地图 YAML 路径 |
| `map_id` | 空 | `service` 按 ID 取图，无符号 64 位整数；与 `map_name` 二选一 |
| `map_name` | 空 | `service` 按名称取图；与 `map_id` 二选一 |
| `map_origin_top_left` | `false` | 仅当文件地图 YAML 的原点采用图像左上角约定时设为 `true` |
| `map_topic` | `/open_pnc/static_map` | 完整导航地图输出；感知模式下不得与 `occupancy_topic` 相同 |
| `occupancy_topic` | `/open_perception/occupancy_grid` | 感知模式下的占用栅格输入 |
| `lidar_topic` | 空 | 雷达模式的 `PointCloud2` 输入，空时使用 `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud` |
| `lidar_min_height` | 空 | `map` 坐标中的点云最低高度，空时为 −0.85 m |
| `lidar_max_height` | 空 | `map` 坐标中的点云最高高度，空时为 0.5 m（`open`）或 0.8 m（`closed`）；须大于下限 |
| `odom_topic` | 空 | 里程计话题，空时为 `/Odometry`（`open`）或 `/slam/lidar_odom`（`closed`） |
| `turn_rate_frame` | 空 | 角速度估计参考帧，空时为 `camera_init`（`open`）或 `map`（`closed`）；可设为平台提供的连续里程计帧 |
| `params_file` | 空 | 自定义导航 YAML；空时使用包内 `config/nav2.yaml` |
| `dds_profile` | 空 | 为子节点指定可读的 DDS XML；空时保留当前终端已加载的环境 |
| `use_cmd_vel_bridge` | `true` | 是否启动运控速度桥；仅做静态联调时设为 `false` |
| `register_input_source` | `true` | 速度桥启动时是否注册或启用 MC 输入源；设为 `false` 不会关闭速度桥或禁止速度发布 |
| `readiness_timeout` | `60.0` | 等待地图与新鲜定位 TF 的超时（秒），须大于 0 |
| `nav2_start_delay` | `0.0` | 就绪后的额外启动延时（秒），非负，不能替代就绪检查 |
