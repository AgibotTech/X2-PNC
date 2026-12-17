# open_pnc 架构说明

[English](../en/architecture.md) · [仓库首页](../../README-cn.md) · [接口参考](interfaces.md)

## 目录

1. [模块边界](#1-模块边界)
2. [全流程时序](#2-全流程时序)

## 1. 模块边界

PnC 使用外部定位提供的 TF 和里程计。开源定位使用 `body_zup`，闭源定位使用 `base_link`。底图通过文件或地图服务取得，必须与定位当前使用的地图一致。避障独立选择外部感知栅格或胸前雷达点云。

## 2. 全流程时序

横向从左到右是启动入口、上游输入、PnC 节点和下游接收方。时间从上往下读。双目相机先把图像交给外部感知，再由感知把栅格交给地图桥。雷达点云直接进入 Nav2。

```mermaid
sequenceDiagram
    participant L as 启动入口
    box 上游输入
        participant S as 地图文件或服务
        participant T as 外部定位
        participant C as 头部双目相机
        participant P as 外部感知
        participant D as 胸前雷达
    end
    box PnC
        participant M as 地图桥
        participant R as 地图与定位就绪检查
        participant N as Nav2 规划与控制
        participant V as 可选速度桥
    end
    box 下游接收方
        participant MC as MC 运控
        participant O as 可视化与任务客户端
    end

    Note over L,R: 初始化与输入就绪
    L->>L: 校验模式、参数和 Nav2 覆盖包
    L->>M: 启动所选地图桥
    L->>R: 启动就绪检查
    alt 文件地图
        M->>S: 读取 YAML 和图像
    else 服务地图
        M->>S: 按 ID 或名称请求地图
    end
    opt 底图有效
        M-->>R: 发布 OccupancyGrid
    end
    T-->>R: 提供基座到 map 的 TF
    alt 有效地图且 TF 新鲜
        R-->>L: 就绪检查通过
        L->>L: 等待配置的启动延时
        par 启动 Nav2
            L->>N: 启动节点和生命周期管理器
            N->>N: 配置并激活托管节点
        and 启动可选速度桥
            opt 启用速度桥
                L->>V: 与 Nav2 同批启动
            end
        end
        Note over M,O: 运行与结果输出
        M-->>N: 提供完整地图
        T-->>N: 提供定位 TF 和里程计
        alt 感知避障
            C-->>P: 双目图像
            P-->>M: 感知栅格
            T-->>M: 栅格投影所需 TF
            M-->>N: 融合有效栅格并更新完整地图
        else 雷达避障
            D-->>N: 点云进入 ObstacleLayer
        end
        N-->>O: 发布局部和全局代价地图
        opt 客户端发起导航任务
            O->>N: 通过 /navigate_to_pose 提交目标
            loop 任务执行期间
                N->>N: 规划路径、跟踪路径并按需重规划
                N-->>O: 发布规划路径并返回执行反馈
                opt 速度桥启用且可用
                    N-->>V: 速度输出
                    V-->>MC: 转发运控消息
                end
                opt 规划或跟踪失败
                    N->>N: 行为树尝试恢复并重试
                end
            end
            N-->>O: 返回任务最终状态（成功、失败或取消）
        end
    else 地图桥退出或就绪检查失败
        L->>L: 触发关闭
    end
    Note over L,MC: 停止与清理
    L-->>M: 停止地图桥（若仍在运行）
    L-->>N: 停止 Nav2（若已启动）
    opt 速度桥已启动
        L-->>V: 停止速度桥
        V-->>MC: 退出清理时尝试发送零速度
    end
    L->>L: 清理临时参数文件
```

启动门控只检查底图和基座 TF。雷达、感知栅格和里程计须另外确认。地图桥退出会关闭本次 launch。外部定位、传感器和感知由各自的进程管理。速度桥退出时尝试发送零速度，实际停车以现场状态为准。

在 `perception` 模式下，局部和全局 costmap 均使用静态层和膨胀层，共用 感知地图桥发布的融合地图。输入栅格中的 `0`（空闲）和 `100`（占用）可覆盖底图，包括静态墙。其他值保留地图内容和观测时间。地图桥按输入栅格的尺寸和分辨率投影其覆盖区域，融合结果变化时发布完整地图。

地图桥默认以 5 Hz 检查变化和过期情况。每格在超过 2 秒没有有效观测后恢复为底图值。输入栅格的默认最大年龄为 2 秒，从其他坐标帧投影时所用最新 TF 的默认最大年龄为 1 秒。

时序依据源码静态核对。[启动入口](../../src/open_pnc_bringup/launch/open_pnc.launch.py) · [就绪检查](../../src/open_pnc_bringup/open_pnc_bringup/navigation_ready.py) · [感知地图桥](../../src/open_pnc_bringup/open_pnc_bringup/ffs_map_bridge.py)
