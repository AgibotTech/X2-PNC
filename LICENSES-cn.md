# 许可证与授权范围

**简体中文** | [English](LICENSES.md)

本文件说明 open_pnc 各部分的现有许可记录及待确认事项，**不是对整个模块授予统一许可证**，也不替代第三方许可原文。公开源码或免费提供不等于完成授权；本模块目前不应整体标为 Apache-2.0、MIT 或“已完成开源合规”。

## 自研代码与文档

自研 bringup、桥接、启动配置、工具及文档的版权归属和对外授权范围尚待确认。 根目录 [LICENSE](LICENSE) 载有木兰宽松许可证第 2 版及其适用声明，而包元数据仍未声明有效许可证。这一冲突需要权利方核实并统一；本记录不选择许可证或更改现有声明。

- [open_pnc_bringup/package.xml](src/open_pnc_bringup/package.xml) 和 [setup.py](src/open_pnc_bringup/setup.py) 的许可字段仍为 `TODO: License declaration`，不是有效的许可证名称。
- 本次整理不替自研部分选择许可证，不修改现有包字段。
- 对上游代码的修改仍需满足上游适用的许可条件，不能因属于本项目的改动就视为不受原许可约束。

## 随仓库保存的第三方源码

| 范围 | 现有许可记录 | 原文与来源 |
|---|---|---|
| `src/open_pnc_bringup/nav2_overrides/nav2_controller/` | Apache-2.0 | [许可原文](src/open_pnc_bringup/nav2_overrides/nav2_controller/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/` | Apache-2.0 | [许可原文](src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_behaviors/` | Apache-2.0 | [许可原文](src/open_pnc_bringup/nav2_overrides/nav2_behaviors/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/` | Apache-2.0 | [许可原文](src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/LICENSE) |

这四个包基于 Nav2 Humble 1.1.18。上游来源、扩展功能及隔离构建方式见 [覆盖包说明](src/open_pnc_bringup/nav2_overrides/README-cn.md)。保留各包独立的许可证和源文件声明；这些 Apache-2.0 文本**不替其他自研文件或全部运行依赖授予许可**。

## 构建和运行依赖

基础 Nav2、BehaviorTree.CPP、ROS 2、SDK 以及 Eigen、OpenCV、Ruckig 等依赖的使用版本和取得方式见 [README](README-cn.md) 与 [固定源码清单](tools/nav2/nav2.repos)。这些材料是依赖/来源记录，不是统一授权证明。

- 用户另行取得的依赖遵循其实际版本的 LICENSE、NOTICE 和其他适用条款。
- 如另行交付安装环境、镜像或编译产物，应按**实际包含的内容**补齐许可、版权、NOTICE、修改说明及其他适用材料，不能只附本文件。
- 本模块可接入外部定位和感知服务；这种接入不替外部模块的模型、代码或引擎授予使用权，也不解除其用途限制。

## 分发与公开前待办

- [ ] 确认自研代码、文档的权利人、授权范围及实际许可证，再统一更新对应包字段。
- [ ] 核对实际使用的上游版本及改动，保留原始版权/许可声明，并按适用条款提供修改说明和 NOTICE。
- [ ] 审核组件的实际组合、链接和派生关系；目录分开不代表已完成许可证兼容性审查。
- [ ] 对源码包、ROS 安装产物和镜像分别检查许可材料是否随交付保留；源目录有 LICENSE 不代表安装产物一定带有它。
- [ ] 若发布完整 SDK，核对打包和脱敏后的许可原文是否完整、未被改写。

原始许可证、版权和声明保留在组件目录中，不为统一外观搬动或删除。上述待办是本项目的发布准备事项，不改变第三方许可证已经授予的权利。

GitHub 不一定会将本模块的混合许可说明自动识别为某一种标准许可证；不要为获得自动识别而给整个模块套用第三方组件的许可证。
