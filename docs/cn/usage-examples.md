# open_pnc 使用示例

[English](../en/usage-examples.md) · [仓库首页](../../README-cn.md) · [接口参考](interfaces.md)

## 目录

1. [联调准备](#1-联调准备)
2. [开源定位与感知栅格](#2-开源定位与感知栅格)
3. [开源定位与雷达点云](#3-开源定位与雷达点云)
4. [闭源定位与感知栅格](#4-闭源定位与感知栅格)
5. [闭源定位与雷达点云](#5-闭源定位与雷达点云)
6. [只读检查](#6-只读检查)
7. [启动参数](#7-启动参数)

## 1. 联调准备

1. 按[上手指南](getting-started.md)构建，并在每个新容器 Bash 中[加载运行环境](getting-started.md#5-加载并检查运行环境)。任一步失败都不要继续。
2. 按[安全声明](../../README-cn.md#3-安全声明)由现场人员确认机器人静止、无其他运动指令来源、硬件急停可用。保留本路线依赖的外部定位、地图和传感器服务；使用原生定位时不要停 `slam`。PnC 不启动外部服务。下列四种命令均关闭速度桥；不要发送导航目标或在 RViz 点击导航目标工具。
3. 确认外部定位正在使用的地图，按路线准备下列其中一种输入。PnC 的取图参数不会切换外部定位地图。
   - **文件**：从定位模块的导出结果或现场人员取得实际的容器内 YAML 路径，核对它与定位所用地图对应，并检查 YAML 的 `image` 文件也在容器内可读（相对路径以 YAML 所在目录解析）。不假设 `extra/slam` 的安装目录、数据库名或输出目录。不要传 `.db`、PCD 或服务返回的内部 `map_path`。
   - **服务**：向现场人员确认定位当前使用的地图；如需列出已存地图，可参考厂商 SLAM 文档的 `GetStoredMapNames`。使用实际 ID 或名称，二选一。仅看到服务或已存地图列表，不代表已确认当前定位地图。

下列输入都由外部提供。TF 是坐标系变换，两种障碍物数据都要求消息中的实际 `header.frame_id` 可变换到 `map`。

| 路线 | 定位 TF · 默认里程计 | 地图输入 | 障碍物输入 |
| --- | --- | --- | --- |
| `open + perception` | `map → body_zup` · `/Odometry` | 文件 YAML 与图像 | 新鲜 `OccupancyGrid`，默认 `/open_perception/occupancy_grid` |
| `open + lidar` | `map → body_zup` · `/Odometry` | 文件 YAML 与图像 | 新鲜 `PointCloud2`，默认胸前雷达话题 |
| `closed + perception` | `map → base_link` · `/slam/lidar_odom` | 地图服务：ID | 新鲜 `OccupancyGrid`，默认 `/open_perception/occupancy_grid` |
| `closed + lidar` | `map → base_link` · `/slam/lidar_odom` | 地图服务：名称 | 新鲜 `PointCloud2`，默认胸前雷达话题 |

默认胸前雷达话题为 `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`；雷达路线不需要 FFS 感知栅格。现场话题或高度范围与默认不同时，核对[启动参数](#7-启动参数)。启动门控只检查底图和新鲜的基座 TF，不检查里程计或实时障碍物输入。

## 2. 开源定位与感知栅格

输入 YAML 路径。若栅格帧为 `base_link`，除定位基座的 TF 外，还必须有 `map → base_link`。 在已加载环境的 **PnC 容器 · 仓库根目录**执行：

```bash
read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
  test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=open obstacle_source:=perception \
    "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
```

## 3. 开源定位与雷达点云

输入 YAML 路径。此路线与上手指南相同，不启动 FFS 融合桥；核对点云高度范围。 在已加载环境的 **PnC 容器 · 仓库根目录**执行：

```bash
read -r -p 'Map YAML path inside the container: ' MAP_YAML &&
  test -n "$MAP_YAML" && test -r "$MAP_YAML" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=open obstacle_source:=lidar \
    "map_path:=$MAP_YAML" use_cmd_vel_bridge:=false
```

## 4. 闭源定位与感知栅格

输入当前定位地图的无符号 64 位 ID。若感知以 `base_link` 发布，定位的 TF 链也可用于栅格。 在已加载环境的 **PnC 容器 · 仓库根目录**执行：

```bash
read -r -p 'Stored map ID: ' MAP_ID &&
  [[ "$MAP_ID" =~ ^[0-9]+$ ]] &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=closed obstacle_source:=perception \
    "map_id:=$MAP_ID" use_cmd_vel_bridge:=false
```

## 5. 闭源定位与雷达点云

输入当前定位地图的确切名称；命令中的引号保留名称中的空格。核对点云高度范围。 在已加载环境的 **PnC 容器 · 仓库根目录**执行：

```bash
read -r -p 'Stored map name: ' MAP_NAME &&
  test -n "$MAP_NAME" &&
  ros2 launch open_pnc_bringup open_pnc.launch.py \
    localization_source:=closed obstacle_source:=lidar \
    "map_name:=$MAP_NAME" use_cmd_vel_bridge:=false
```

## 6. 只读检查

1. 查看启动终端。`Selected map and localization TF are ready` 表示底图和定位 TF 通过门控；若超时，先查地图文件或服务，再查基座 TF 是否新鲜。`Managed nodes are active` 表示导航节点已激活，不代表动态障碍物输入已准备好。
2. 在另一个已加载相同环境的 **PnC 容器 · 仓库根目录**运行以下只读命令。四个状态应为 `active`，节点列表应没有 `/cmd_vel_bridge`；服务路线还应找到对应的 `GetStoredMap` 或 `GetStoredMapByName`。发现服务不证明取图成功。

   ```bash
   ros2 lifecycle get /controller_server
   ros2 lifecycle get /planner_server
   ros2 lifecycle get /behavior_server
   ros2 lifecycle get /bt_navigator
   ros2 node list
   ros2 service list -t
   ros2 topic list -t
   ```

3. 在同一检查终端运行下列定位与里程计检查中的**对应一组**。应持续看到有效变换和新数据；没有输出时，核对上游服务、话题、DDS 和时间戳。每条持续运行的检查用 `Ctrl+C` 退出后再执行下一条。

   开源定位：

   ```bash
   ros2 run tf2_ros tf2_echo map body_zup
   ros2 topic hz /Odometry
   ```

   闭源定位：

   ```bash
   ros2 run tf2_ros tf2_echo map base_link
   ros2 topic hz /slam/lidar_odom
   ```

4. 在接入同一 ROS 2 网络的 RViz 中将固定帧设为 `map`。查看 `/open_pnc/static_map` 和局部、全局代价地图，核对地图与定位对齐。感知路线添加栅格显示，雷达路线添加 `PointCloud2` 显示；选实际输入话题，确认不断更新、实际消息帧可变换到 `map`，且雷达高度范围适合当前地图。无数据时先用话题列表确认类型；发现话题不等于收到数据。
5. 在启动终端按 `Ctrl+C`，再按第 2 步确认本次启动的节点退出。切换路线时只启动一组命令，重新核对对应地图和上游输入；不要停止仍被其他任务使用的外部服务。

这些检查只核对数据接入和节点状态。不发布消息、不发导航目标、不改变生命周期状态，也不验证实机走行、避障、急停或到点效果。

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
