# open_pnc_bringup

**简体中文** | [English](README.md) | [仓库首页](../../README-cn.md)

本包提供导航启动配置、地图接入和运动控制桥接。定位来源与障碍物来源可独立选择，支持以下四种组合。

| 参数 | 值 | 行为 |
|---|---|---|
| `localization_source` | `open`（默认） | 使用外部开源定位的 `map → camera_init → body_zup`；里程计默认 `/Odometry` |
| | `closed` | 使用外部闭源定位的 `map → … → base_link`；里程计默认 `/slam/lidar_odom` |
| `obstacle_source` | `perception`（默认） | 接收 FFS `/open_perception/occupancy_grid`，按最新 TF 融合进完整底图 |
| | `lidar` | Nav2 ObstacleLayer 直接订阅 PointCloud2，标记障碍并通过射线清除 |

启动导航前，请运行选定的定位和所需的感知节点，并选择与定位一致的地图。定位系统需提供机器人到地图的 TF。闭源定位配 FFS 时，FFS 栅格的 frame 必须能通过 TF 连接到 map，通常将感知固定坐标系设为 `base_link`；开源定位使用 `body_zup`。

## 构建与环境

容器部署和编译见[上手指南](../../docs/cn/getting-started.md)。在每个新的容器终端按[运行环境](../../docs/cn/getting-started.md#5-加载并检查运行环境)加载环境。

启动时会检查四个 C++ 扩展包的版本标记，确认预测刹停、到点判断及生命周期 RPC 超时恢复功能已加载。launch 保留已加载的 SDK、DDS 环境及包优先级；也可传 `dds_profile:=/path/to/profile.xml` 为子节点指定与目标机器人一致的 DDS XML。

生命周期请求等待默认最多 10 秒。若回复丢失，管理器通过 `get_state` 确认目标状态，已完成则继续，不重复发送状态转换；节点明确拒绝、状态不符或无法确认时停止启动并报错。可在参数 YAML 的 `lifecycle_manager.ros__parameters` 下调整 `transition_timeout`（秒）、`state_query_timeout`（默认 2 秒）及 `state_query_attempts`（默认 3 次）。生命周期激活成功仍需按下文验证定位、地图和导航输入。

## 四种启动组合

四种定位与避障组合、地图选择和启动参数见[使用示例](../../docs/cn/usage-examples.md)。

仅做静态联调时传 `use_cmd_vel_bridge:=false`，且不发送导航目标。`register_input_source:=false` 不会关闭速度桥。按[只读检查](../../docs/cn/usage-examples.md#6-只读检查)核对地图、定位和障碍物数据。

## 地图输入

地图接口与 AimDK 的 SLAM 接口章节一致，见 [X2 AimDK 官网](https://x2-aimdk.agibot.com/) 的「SLAM」部分。本包只约定以下输入方式：

- 文件输入：`map_path` 指向标准 YAML，图像路径相对 YAML 解析。保留分辨率和偏航，默认保留 YAML 原点；图像由顶行起始翻转为 ROS 底行起始。只有确知文件使用左上角原点时才传 `map_origin_top_left:=true`。
- 服务输入：传 `map_id` 或 `map_name` 其中之一。分别调用 `/aimdk_5Fmsgs/srv/GetStoredMap` 或 `/aimdk_5Fmsgs/srv/GetStoredMapByName`。按名响应没有有效栅格时，用返回的 `map_id` 再请求 GetStoredMap。
- 优先使用响应的 `map_info + data`，保持服务栅格顺序，不再次翻转。厂商地图服务的 `map_info.origin` 对应左上角像素中心，发布前沿地图负 Y 方向平移 `(height-1) × resolution`，得到 ROS 左下角原点；平移随原点偏航角旋转。数据无效时使用响应里的 `occupancy_map_png + grid_map_info` 生成地图。
- 服务响应的 `map_path` 是机器人内部路径，本包不读取它，不要求访问 run 账户或 MapManagerModule 目录。
- PNG 回退使用文档的像素方向转换，`resolution=1/pixels_per_meter`，底图 origin 为 `(-origin_u/resolution_pixels_per_meter, (origin_v-(height-1))/resolution_pixels_per_meter)`，图像行翻转。BGR 三值调色板可在参数文件的 `static_map_bridge.png_free_bgr/png_obstacle_bgr` 配置；未知颜色保持未知，不将其填为空闲。
- 本包消费占据栅格；服务中的导航拓扑点、路径和虚拟墙 Region 不自动转换为导航约束。

只有有效底图和新鲜 `map → robot_base_frame` TF 都到达后，才启动 Nav2；只有启用时才启动 MC 速度桥。服务等待超时或地图加载失败会终止启动。

## 障碍物输入

**perception**：局部和全局 costmap 都只启用静态层和膨胀层，共用 FFS 融合桥发布的地图。感知已知格优先：`0`（空闲）和 `100`（障碍）覆盖底图，包括静态墙；未知格不覆盖，也不刷新已有观测的记忆时间。仅计算感知栅格实际覆盖的局部区域（尺寸由输入消息决定，不固定为8×8米），并在结果变化时发布完整融合地图。每格距最后一次有效观测超过2秒后恢复底图；持续有效观测会刷新记忆。默认每帧栅格最大年龄2秒、记忆2秒、最新TF最大年龄1秒。没有新感知时发布结果回退到静态底图。

**lidar**：不启动 FFS 融合桥，静态底图直接发布，局部和全局 costmap 都启用 ObstacleLayer。默认点云是 `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`（PointCloud2，原生 frame 为 `lidar_chest_front`），话题名与 AimDK 的 HAL 传感器文档一致，见 [X2 AimDK 官网](https://x2-aimdk.agibot.com/)。也可通过 `lidar_topic:=...` 接入已有的 SLAM 点云。

雷达标记范围 4 米、射线清除范围 5 米；静态层使用 Maximum 合并，清除不会抹掉底图墙体。已标记的雷达障碍需要通过射线重新观测到空闲才会清除。雷达路线不经过 FFS 的地面分割。

`lidar_min_height` / `lidar_max_height` 是 **costmap 全局 map 坐标**的高度裁剪。开源定位默认值为 `-0.85 / 0.5m`；闭源默认 `-0.85 / 0.8m`。默认值假定地面约为 `map.z=-1m`，闭源范围对应离地约 `0.15～1.8m`。它们与定位地图的 Z 原点相关，换地图/安装高度时应显式配置，不能当作统一离地高度；固定阈值不执行坡面地面识别。该范围同时设置到雷达观测源和 ObstacleLayer 图层，避免图层默认下限再次过滤负 Z 障碍。

## 转向与到点参数

导航参数位于 `src/open_pnc_bringup/config/nav2.yaml`，地图通过启动参数选择。

- 终点容差 0.35m、0.45rad；同目标重规划保留已到达位置状态，发新速度前先判断是否到达。
- 途中原地对齐进入角度 75°；`FollowPath.path_turn_exit_angle=0.349065850`（20° 目标残余），响应余量 0.25 秒、制动估计 1.6rad/s²。
- 提前发零后至少等 0.3 秒；实测角速度低于 0.12rad/s 持续 0.2 秒才交回路径跟踪。2 秒无法确认停稳则报失败，重试期间保持刹停。
- Spin 也提前刹停并确认停稳，制动估计 1.0rad/s²，恢复角度容差 0.45rad。
- 原地速度下限 0.8、上限 0.85rad/s；行进转弯不抬高最低角速度，明确零指令立即下发。
- 开源转速参考帧为 camera_init；闭源默认 map（接口仅保证 map 到 base_link）。若平台提供连续 odom 帧，建议传 `turn_rate_frame:=odom`，减少定位修正对角速度估计的影响。最新反馈超过 0.3 秒、异常跳变或冻结会被拒绝。

`20°` 是预测余量，不代表必须精确停到 20°。制动估计和响应时间仍需要结合真实步态、地面和日志确认。日志关键字为 `PATH_TURN`、`SPIN_BRAKE`。

## 源码结构

- `open_pnc_bringup/mode_config.py`：四种组合的配置生成和输入校验。
- `static_map_bridge.py` / `stored_map_client.py` / `map_codec.py`：文件、服务地图输入。
- `ffs_map_bridge.py` / `grid_projection.py` / `tf_listener.py`：感知栅格融合和 TF 接收。
- `cmd_vel_bridge.py`：导航速度到 MC 指令的转换、限速与停车处理。
- [覆盖包说明](nav2_overrides/README-cn.md)：四个 Nav2 扩展包，保留上游版权与 Apache-2.0 许可证。
