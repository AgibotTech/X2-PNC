# Nav2 1.1.18 source overrides

These four packages extend Nav2 Humble 1.1.18 with arrival detection, predictive rotation braking and lifecycle RPC recovery:

- nav2_controller: preserve same-goal XY arrival state across replanning and check arrival before publishing velocity.
- nav2_regulated_pure_pursuit_controller: predictive stopping and measured-yaw settling for path alignment.
- nav2_behaviors: predictive stopping for recovery Spin.
- nav2_lifecycle_manager: bounded service discovery/response waits and state reconciliation after a lost transition reply. Explicit rejection and unconfirmed states fail startup; transitions are never blindly resent.

Upstream: https://github.com/ros-navigation/navigation2 (Nav2 1.1.18).
Original copyright notices and package metadata are retained; each package contains the Apache-2.0 license.

COLCON_IGNORE isolates these sources from the SDK's ordinary package discovery. Build them explicitly with ../tools/build_nav2_overrides.py against a matching Nav2 1.1.18 underlay. This directory contains source only, no robot binaries or absolute build-prefix files.

Each package installs open_pnc_revision.json. The launch checks these installed markers so unpatched system packages cannot silently ignore the custom parameters.

Lifecycle RPC parameters (seconds): `transition_timeout` defaults to 10.0, `state_query_timeout` to 2.0, and `state_query_attempts` to 3. Each query has its own finite deadline; queries are separated by 100 ms when retrying. Timeouts must be in [0.001, 3600] and attempts in [1, 10]. These settings do not change the DDS configuration or bypass map/TF readiness and lifecycle bonds.

External lifecycle management is disabled by default: `enable_management_service: false`
means `/lifecycle_manager/manage_nodes` is not created. Autostart, internal recovery,
bonds and the read-only `is_active` service remain available. This parameter is
read-only after startup, so a remote parameter update cannot expose the service.
Existing external manager clients require an explicit startup opt-in
(`enable_management_service: true`) and deployment-side DDS Security permissions.
This switch is not caller authentication. Direct lifecycle services on managed
nodes, navigation actions and velocity topics also require DDS access control;
a namespace or ROS_DOMAIN_ID alone is not an authorization boundary.
