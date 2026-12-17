# open_pnc 接口参考

[English](../en/interfaces.md) · [仓库首页](../../README-cn.md) · [使用示例](usage-examples.md)

## 目录

1. [使用的传感器](#1-使用的传感器)
2. [输入接口](#2-输入接口)
3. [输出接口](#3-输出接口)

以下名称基于 AimDK 1.2 对应的本仓启动配置（默认参数、无命名空间或重映射），经源码静态核对，未做实机 ROS 图谱验证。

## 1. 使用的传感器

PnC 自身不采集图像，也不订阅相机、深度图、IMU 或感知点云。它直接连接传感器原始数据只有一种情况：**`obstacle_source=lidar` 时，Nav2 的 ObstacleLayer 直接订阅胸前雷达点云**。默认的 `obstacle_source=perception` 下，PnC 不接触任何传感器原始话题，只接收感知算好的二维栅格。

| 传感器 | 数据路径 | PnC 是否直接读 | 什么情况下用 |
| --- | --- | --- | --- |
| X2 胸前雷达 | HAL 发布 `sensor_msgs/msg/PointCloud2` 至 `/aima/hal/sensor/lidar_chest_front/lidar_pointcloud`，原生帧 `lidar_chest_front` | **是**，Nav2 局部和全局 ObstacleLayer 直接订阅 | 仅 `obstacle_source=lidar`。可用 `lidar_topic` 换成其他 `PointCloud2`；点云帧必须能经 TF 转换到 `map` |
| X2 头部前向双目相机 | 由上游感知读取，输出 `/open_perception/occupancy_grid` | **否**，PnC 不订阅相机图像、深度图或感知点云 | 仅 `obstacle_source=perception`（默认）。PnC 只接收栅格，不启用雷达 ObstacleLayer |

两种避障模式互斥，同一时刻只有一条路径生效。雷达模式在全局 `map` 坐标裁剪点云高度，不做感知那套地面分割；点云标记和射线清除不会改写底图静态墙。配置见 [`mode_config.py`](../../src/open_pnc_bringup/open_pnc_bringup/mode_config.py)。

## 2. 输入接口

| 接口 | 类型或格式 | 来源、用途与条件 |
| --- | --- | --- |
| `/tf`、`/tf_static` | `tf2_msgs/msg/TFMessage` | 外部定位及机器人 TF 提供者。开源定位需保证 `map → body_zup` 可达（典型为 `map → camera_init → body_zup`）；闭源定位需保证 `map → base_link` 可达，不要求固定中间帧。启动门控要求有效底图和新鲜基座 TF，最新变换时间戳须非零且至多约 1 秒旧 |
| `/Odometry` 或 `/slam/lidar_odom` | `nav_msgs/msg/Odometry` | 分别为开源、闭源定位默认话题，供 Nav2 导航器和控制器使用；由 `odom_topic` 覆盖。不能用里程计话题替代定位 TF |
| `/open_perception/occupancy_grid` | `nav_msgs/msg/OccupancyGrid` | 上游感知发布的占用栅格，只有 `perception` 模式订阅；`occupancy_topic` 可覆盖。订阅为 Best Effort、Volatile（深度 1），按栅格 `header.frame_id` 查最新 TF 到 `map`。若上游使用 `base_link`，开源定位组合也要保证该帧可达；已在 `map` 的栅格无需转换 |
| `map_path` | 地图 YAML 和图像 | 容器可读文件。`map_source=auto` 时为开源定位默认来源；`file` 可显式选择。相对图像路径以 YAML 所在目录解析 |
| `/aimdk_5Fmsgs/srv/GetStoredMap`、`/aimdk_5Fmsgs/srv/GetStoredMapByName` | `aimdk_msgs/srv/GetStoredMap`、`aimdk_msgs/srv/GetStoredMapByName` | AimDK SLAM 地图服务。`map_source=auto` 时为闭源定位默认来源；`service` 可显式选择。PnC 按 `map_id` 或 `map_name` 取图，二选一；按名响应无有效栅格时按返回 ID 重查 |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | Nav2 导航目标接口；静态联调时请勿发送目标 |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Nav2 控制器和行为服务器输出，也是本仓速度桥的输入；仅在启动该桥时被桥接到运控 |

文件和服务两种来源都必须与定位使用的地图一致。服务取图优先使用 `map_info + data`，可回退到响应内的 `occupancy_map_png + grid_map_info`；不读取响应中的机器人内部 `map_path`，也不自动把拓扑和虚拟墙转换为导航约束。`GetStoredMapNames` 可供联调人员查找已存地图，PnC 不调用它来自动选图。

源码：[启动与接线](../../src/open_pnc_bringup/launch/open_pnc.launch.py) · [就绪检查](../../src/open_pnc_bringup/open_pnc_bringup/navigation_ready.py) · [感知融合](../../src/open_pnc_bringup/open_pnc_bringup/ffs_map_bridge.py) · [地图客户端](../../src/open_pnc_bringup/open_pnc_bringup/stored_map_client.py)

## 3. 输出接口

| 接口 | 类型 | 发布者、用途与条件 |
| --- | --- | --- |
| `/open_pnc/static_map` | `nav_msgs/msg/OccupancyGrid` | 地图桥以 `map` 帧发布完整栅格，Reliable、Transient Local（深度 1）。`lidar` 模式发布底图；`perception` 模式将 感知栅格的已知格覆盖到底图上，空闲观测也可覆盖静态墙；各格观测过期后恢复为底图值。详见[融合行为](architecture.md#2-全流程时序)。`map_topic` 同时修改发布话题和 Nav2 静态层订阅 |
| `/local_costmap/costmap`、`/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | Nav2 局部滚动代价地图和固定的全局代价地图，均使用 `map` 帧，可用于可视化；不等同于地图桥输出 |
| `/plan` | `nav_msgs/msg/Path` | Nav2 规划器产生的全局路径；没有规划请求时不应期待路径数据 |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | 导航内部速度输出，不是 MC 接口；关闭桥接不改变此话题的用途 |
| `/aima/mc/locomotion/velocity` | `aimdk_msgs/msg/McLocomotionVelocity` | 仅速度桥启用时由 PnC 发布给 MC；桥默认通过 `/aimdk_5Fmsgs/srv/SetMcInputSource`（`aimdk_msgs/srv/SetMcInputSource`）注册或启用输入源。静态联调应关闭整个速度桥，而不是只关闭注册 |

生命周期管理器提供只读状态服务 `/lifecycle_manager/is_active`（`std_srvs/srv/Trigger`）。外部生命周期管理服务 `/lifecycle_manager/manage_nodes` 默认关闭，受管节点仍会在启动时自动配置并激活。

PnC 不广播定位 TF。源码：[地图发布](../../src/open_pnc_bringup/open_pnc_bringup/static_map_bridge.py) · [Nav2 参数](../../src/open_pnc_bringup/config/nav2.yaml) · [MC 速度桥](../../src/open_pnc_bringup/open_pnc_bringup/cmd_vel_bridge.py)
