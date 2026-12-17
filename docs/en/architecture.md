# open_pnc Architecture

[简体中文](../cn/architecture.md) · [Repository home](../../README.md) · [Interface reference](interfaces.md)

## Contents

1. [Module boundaries](#1-module-boundaries)
2. [End-to-end sequence](#2-end-to-end-sequence)

## 1. Module boundaries

PnC uses TF and odometry from external localization. Open-source localization uses `body_zup`, and closed-source localization uses `base_link`. The base map comes from a file or a map service and must match the map currently used by localization. Obstacle avoidance uses either an external perception grid or a point cloud from the chest lidar. This choice is independent of the localization mode.

## 2. End-to-end sequence

Read time from top to bottom. From left to right, the columns show the launch entry point, upstream inputs, PnC nodes, and downstream consumers. The stereo cameras feed external perception, which sends an occupancy grid to the map bridge. Lidar point clouds go directly to Nav2.

```mermaid
sequenceDiagram
    participant L as Launch entry point
    box Upstream inputs
        participant S as Map file or service
        participant T as External localization
        participant C as Head stereo cameras
        participant P as External perception
        participant D as Chest lidar
    end
    box PnC
        participant M as Map bridge
        participant R as Map and localization readiness check
        participant N as Nav2 planning and control
        participant V as Optional velocity bridge
    end
    box Downstream consumers
        participant MC as MC motion control
        participant O as Visualization and task clients
    end

    Note over L,R: Initialization and input readiness
    L->>L: Validate modes, parameters, and Nav2 override packages
    L->>M: Start the selected map bridge
    L->>R: Start the readiness check
    alt File-based map
        M->>S: Read YAML and map image
    else Service-based map
        M->>S: Request a map by ID or name
    end
    opt Valid base map
        M-->>R: Publish OccupancyGrid
    end
    T-->>R: Provide TF from the robot base frame to map
    alt Valid map and fresh TF
        R-->>L: Exit successfully
        L->>L: Apply the configured startup delay
        Note over L,V: Nav2 and the optional bridge share one startup batch
        par Nav2 startup
            L->>N: Start Nav2 nodes and the lifecycle manager
            N->>N: Configure and activate managed nodes
        and Velocity bridge startup
            opt Velocity bridge enabled
                L->>V: Start the velocity bridge
            end
        end
        Note over M,O: Navigation and outputs
        M-->>N: Provide the full map
        T-->>N: Provide localization TF and odometry
        alt Perception-based obstacle avoidance
            C-->>P: Provide stereo images
            P-->>M: Provide the perception grid
            T-->>M: Provide TF for grid projection
            M-->>N: Fuse valid grids and publish the updated full map
        else Lidar-based obstacle avoidance
            D-->>N: Feed the point cloud to ObstacleLayer
        end
        N-->>O: Publish local and global costmaps
        opt The client starts a navigation task
            O->>N: Submit a goal through /navigate_to_pose
            loop While the task is active
                N->>N: Plan and follow the path, replanning as needed
                N-->>O: Publish the planned path and send execution feedback
                opt Velocity bridge enabled and available
                    N-->>V: Publish velocity commands
                    V-->>MC: Forward motion control messages
                end
                opt Planning or path following fails
                    N->>N: The behavior tree attempts recovery and retries
                end
            end
            N-->>O: Return the final task status (succeeded, aborted, or canceled)
        end
    else Map bridge exits during startup or readiness check fails
        L->>L: Trigger shutdown
    end
    Note over L,MC: Shutdown and cleanup
    L-->>M: Stop the map bridge if still running
    L-->>N: Stop Nav2 if started
    opt Velocity bridge was started
        L-->>V: Stop the velocity bridge
        V-->>MC: Attempt to send zero velocity during cleanup
    end
    L->>L: Remove the temporary parameter file
```

The startup gate checks the base map and robot base TF. Verify lidar data, perception grids, and odometry separately. The map bridge exiting at any point triggers launch shutdown. External localization, sensors, and perception are managed by their own processes. The velocity bridge attempts to send zero velocity on exit. Confirm the robot's actual stopped state on site.

In `perception` mode, both costmaps use the static and inflation layers and share the fused map published by the perception map bridge. Input cells with value `0` (free) or `100` (occupied) override the base map, including static walls. Other values leave the map and observation timestamp unchanged. The bridge projects the region covered by the input grid using its dimensions and resolution. On a change, it publishes the full fused map.

The bridge checks for changes and expiry at 5 Hz by default. Each cell returns to its base-map value after 2 s without a valid observation of that cell. The default maximum grid age is 2 s, and the latest TF used to project a grid from another frame can be at most 1 s old.

The sequence is based on static source inspection. [Launch entry point](../../src/open_pnc_bringup/launch/open_pnc.launch.py) · [Readiness check](../../src/open_pnc_bringup/open_pnc_bringup/navigation_ready.py) · [Perception map bridge](../../src/open_pnc_bringup/open_pnc_bringup/ffs_map_bridge.py)
