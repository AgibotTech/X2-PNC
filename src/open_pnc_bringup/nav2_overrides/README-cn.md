# Nav2 1.1.18 源码覆盖包

**简体中文** | [English](README.md) | [启动包说明](../README-cn.md)

## 1. 覆盖包的改动

这四个包基于 Nav2 Humble 1.1.18，增加了到点判定、预测式旋转制动和生命周期服务调用恢复：

- `nav2_controller`：向同一目标重规划时保留 XY 到达状态，发布速度前检查是否已到达。
- `nav2_regulated_pure_pursuit_controller`：路径对齐时提前制动，并以实测偏航角速度确认停稳。
- `nav2_behaviors`：为 Spin 恢复行为增加预测制动。
- `nav2_lifecycle_manager`：为服务发现和响应设置有限等待时间。转换回复丢失时重新查询状态，不盲目重发；明确拒绝或无法确认状态时启动失败。

上游为 [Nav2 1.1.18](https://github.com/ros-navigation/navigation2)。保留原始版权声明及包元数据，各包均包含 Apache-2.0 许可证。

## 2. 独立构建

常规部署按[上手指南](../../../docs/cn/getting-started.md)构建。`COLCON_IGNORE` 让 SDK 常规构建不自动发现此处的源码。若只构建这四个包，先加载匹配的 Nav2 1.1.18 源码底层，再在 **PnC 容器 Bash · 仓库根目录**执行：

```bash
python3 src/open_pnc_bringup/tools/build_nav2_overrides.py --workspace nav2_overrides_ws
```

成功后每个包在 `nav2_overrides_ws/install` 下安装 `open_pnc_revision.json`；启动时检查这些标记，防止误加载不含自定义功能的包。本目录只含源码，不含实机二进制文件或绝对构建前缀文件。

## 3. 生命周期服务参数

`transition_timeout` 默认 10.0 秒，`state_query_timeout` 默认 2.0 秒，`state_query_attempts` 默认 3 次。每次查询都有独立的有限等待时间，重试间隔 100 ms。超时范围为 `[0.001, 3600]` 秒，查询次数范围为 `[1, 10]`。这些设置不改变 DDS 配置，也不绕过地图、TF 就绪检查或生命周期连接监测（bond）。

默认 `enable_management_service: false`，不创建 `/lifecycle_manager/manage_nodes`；自动启动、内部恢复、bond 和只读 `is_active` 服务仍可使用。该参数启动后只读，远程参数更新不能启用此服务。现有外部管理客户端需要在启动时显式设置 `enable_management_service: true`，并配置部署侧 DDS Security 权限。此开关不验证调用者身份。被管节点的直接生命周期服务、导航 action 和速度话题同样需要 DDS 访问控制；只设置命名空间或 `ROS_DOMAIN_ID` 不能隔离权限。
