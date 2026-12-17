#!/usr/bin/env python3
"""
cmd_vel_bridge -- bridges Nav2's /cmd_vel (geometry_msgs/Twist) to the MC's
/aima/mc/locomotion/velocity (aimdk_msgs/McLocomotionVelocity).

What it does:
  1. Claims the MC input source on startup via SetMcInputSource: ADD (1001), falling back to
     ENABLE (2001) when the source name is already registered. Acceptance is decided by
     response.header.code == 0. MC silently ignores velocities from a source it has not
     accepted, so a refused registration is fatal.
     source_name='node', priority=70 (must outrank app_proxy at 60), timeout=1000.
  2. Subscribes to /cmd_vel and republishes to /aima/mc/locomotion/velocity at 50Hz.
  3. Watchdog: no new /cmd_vel for > watchdog_timeout (default 0.3s) zeroes the target.
  4. Axis mapping: Twist.linear.x->forward, linear.y->lateral, angular.z->angular.
  5. Preserve low linear commands and moving-turn curvature. The configured
     angular startup floor applies to pure rotation only (0.8 rad/s in this deployment).
  6. Ruckig limits acceleration/jerk for nonzero commands. Zero, watchdog expiry,
     and direction reversal clear the relevant internal velocity/acceleration state.
     Zero MC commands are sent immediately; physical braking remains the MC's job.

Safety: this node publishes velocity commands to MC. Stop the closed-source PnC before
starting it to avoid competing input-source registrations. register_input_source:=false
skips registration only; velocity publishing remains enabled. For software-only launch
checks, use use_cmd_vel_bridge:=false.
"""

import math

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist
from aimdk_msgs.msg import McLocomotionVelocity, McInputAction, MessageHeader
from aimdk_msgs.srv import SetMcInputSource

from ruckig import Ruckig, InputParameter, OutputParameter, Result, ControlInterface

INPUT_SOURCE_SERVICE = "/aimdk_5Fmsgs/srv/SetMcInputSource"
CMD_VEL_TOPIC = "/cmd_vel"
MC_VELOCITY_TOPIC = "/aima/mc/locomotion/velocity"

FWD, LAT, ANG = 0, 1, 2


class CmdVelBridge(Node):
    def __init__(self):
        super().__init__("cmd_vel_bridge")

        self.declare_parameter("control_period", 0.02)          # 50Hz
        self.declare_parameter("watchdog_timeout", 0.3)         # s, zero the target on timeout
        self.declare_parameter("deadzone", 0.005)               # magnitude deadzone
        # minimum startup speed (below this MC won't move; raise to this value with sign preserved)
        self.declare_parameter("min_forward", 0.2)
        self.declare_parameter("min_lateral", 0.2)
        self.declare_parameter("min_angular", 0.3)
        self.declare_parameter("raise_min_linear_velocity", False)
        self.declare_parameter("raise_min_angular_while_moving", False)
        # maximum speed (conservative default for safety; raise once the real robot is stable)
        self.declare_parameter("max_forward", 0.4)
        self.declare_parameter("max_lateral", 0.4)
        self.declare_parameter("max_angular", 1.0)
        self.declare_parameter("max_acceleration", [0.5, 0.5, 2.0])
        self.declare_parameter("max_jerk", [2.5, 2.5, 10.0])
        self.declare_parameter("source_name", "node")
        # MC only honours the highest-priority input source. app_proxy (the phone app
        # channel) sits at 60, so a lower value is accepted by the service yet silently
        # ignored by MC: velocities keep being published and the robot never moves, with
        # no error reported. 70 outranks it; lower it to leave the app in control.
        # GetCurrentInputSource reports who currently owns MC.
        self.declare_parameter("input_source_priority", 70)
        self.declare_parameter("register_input_source", True)

        self.dt = float(self.get_parameter("control_period").value)
        self.watchdog_timeout = float(self.get_parameter("watchdog_timeout").value)
        self.deadzone = float(self.get_parameter("deadzone").value)
        self.min_speed = [
            float(self.get_parameter("min_forward").value),
            float(self.get_parameter("min_lateral").value),
            float(self.get_parameter("min_angular").value),
        ]
        self.max_speed = [
            float(self.get_parameter("max_forward").value),
            float(self.get_parameter("max_lateral").value),
            float(self.get_parameter("max_angular").value),
        ]
        self.raise_min_linear = bool(self.get_parameter("raise_min_linear_velocity").value)
        self.raise_min_angular_moving = bool(self.get_parameter("raise_min_angular_while_moving").value)
        self.source_name = self.get_parameter("source_name").value
        self.input_source_priority = int(
            self.get_parameter("input_source_priority").value)

        self.otg = Ruckig(3, self.dt)
        self.inp = InputParameter(3)
        self.out = OutputParameter(3)
        self.inp.control_interface = ControlInterface.Velocity
        self.inp.current_velocity = [0.0, 0.0, 0.0]
        self.inp.current_acceleration = [0.0, 0.0, 0.0]
        self.inp.target_velocity = [0.0, 0.0, 0.0]
        self.inp.target_acceleration = [0.0, 0.0, 0.0]
        self.inp.max_acceleration = [float(x) for x in self.get_parameter("max_acceleration").value]
        self.inp.max_jerk = [float(x) for x in self.get_parameter("max_jerk").value]

        self.pub = self.create_publisher(McLocomotionVelocity, MC_VELOCITY_TOPIC, 10)
        self.sub = self.create_subscription(Twist, CMD_VEL_TOPIC, self._on_cmd_vel, 1)
        self.client = self.create_client(SetMcInputSource, INPUT_SOURCE_SERVICE)

        self._last_cmd_time = None          # watchdog only starts once a cmd_vel has been received
        self._raw_target = [0.0, 0.0, 0.0]  # target velocity after deadzone/min/max shaping

        if bool(self.get_parameter("register_input_source").value):
            if not self._register_input_source():
                self.get_logger().error("[cmd_vel] input source registration failed, node exiting (use register_input_source:=false to skip)")
                raise RuntimeError("SetMcInputSource failed")

        self.timer = self.create_timer(self.dt, self._on_timer)
        self.get_logger().info(
            f"[cmd_vel] ready: {CMD_VEL_TOPIC} -> {MC_VELOCITY_TOPIC} @ {1.0/self.dt:.0f}Hz, "
            f"min={self.min_speed}, max={self.max_speed}, watchdog={self.watchdog_timeout}s, "
            f"raise_min_linear={self.raise_min_linear}, angular_floor_pure_rotation=True, immediate_zero=True")

    def _register_input_source(self) -> bool:
        self.get_logger().info("[cmd_vel] registering input source SetMcInputSource ...")
        timeout_sec = 8.0
        start = self.get_clock().now().nanoseconds / 1e9
        while not self.client.wait_for_service(timeout_sec=2.0):
            if self.get_clock().now().nanoseconds / 1e9 - start > timeout_sec:
                self.get_logger().error("[cmd_vel] timed out waiting for SetMcInputSource")
                return False
            self.get_logger().info("[cmd_vel] waiting for SetMcInputSource ...")

        # ADD first, then ENABLE: ADD is refused when this source name is already
        # registered, which is the normal state after a previous run exited without
        # DELETE. Falling back to ENABLE covers that case.
        if self._call_input_source(McInputAction.INPUTACTION_ADD):
            self.get_logger().info("[cmd_vel] input source registered via ADD")
            return True
        self.get_logger().warning(
            "[cmd_vel] ADD refused (source likely already registered), trying ENABLE ...")
        if self._call_input_source(McInputAction.INPUTACTION_ENABLE):
            self.get_logger().info("[cmd_vel] input source enabled via ENABLE")
            return True
        self.get_logger().error(
            "[cmd_vel] ADD and ENABLE both refused -- MC would ignore every velocity we send")
        return False

    def _call_input_source(self, action_value: int) -> bool:
        """One SetMcInputSource call. True only when MC actually accepted it."""
        req = SetMcInputSource.Request()
        req.action.value = action_value
        req.input_source.name = self.source_name
        req.input_source.priority = self.input_source_priority
        req.input_source.timeout = 1000

        future = None
        for i in range(8):
            req.request.header.stamp = self.get_clock().now().to_msg()
            future = self.client.call_async(req)
            rclpy.spin_until_future_complete(self, future, timeout_sec=0.25)
            if future.done():
                break
            self.get_logger().info(
                f"[cmd_vel] retrying input source action {action_value} ... [{i}]")

        if future is None or not future.done():
            self.get_logger().error(
                f"[cmd_vel] input source action {action_value} call failed/timed out")
            return False
        try:
            resp = future.result()
        except Exception as e:
            self.get_logger().error(
                f"[cmd_vel] input source action {action_value} raised: {e}")
            return False

        # ResponseHeader.code is the verdict: 0 = success, anything else = failure.
        # CommonState 0 is UNKNOWN rather than success, so state alone must not be trusted.
        code = resp.response.header.code
        state = resp.response.state.value
        if code != 0:
            self.get_logger().error(
                f"[cmd_vel] input source action {action_value} refused: "
                f"code={code}, state={state}")
            return False
        self.get_logger().info(
            f"[cmd_vel] input source action {action_value} accepted: "
            f"code=0, state={state}, task_id={resp.response.task_id}")
        return True

    def _reset_axes(self, axes):
        velocity = list(self.inp.current_velocity)
        acceleration = list(self.inp.current_acceleration)
        for i in axes:
            velocity[i] = 0.0
            acceleration[i] = 0.0
        self.inp.current_velocity = velocity
        self.inp.current_acceleration = acceleration

    def _on_cmd_vel(self, msg: Twist):
        raw = [msg.linear.x, msg.linear.y, msg.angular.z]
        if not all(math.isfinite(v) for v in raw):
            self.get_logger().error("[cmd_vel] non-finite request; commanding zero", throttle_duration_sec=1.)
            raw = [0.0, 0.0, 0.0]
        pure_rotation = abs(raw[FWD]) < self.deadzone and abs(raw[LAT]) < self.deadzone
        self._raw_target = [self._shape(raw[i], i, pure_rotation) for i in range(3)]
        self._last_cmd_time = self.get_clock().now()
        # Explicit zero is an MC stop request, not a new Ruckig trajectory.
        # On direction changes, stop that axis before ramping the opposite sign.
        stopped = [i for i in range(3) if self._raw_target[i] == 0.0 or
                   self._raw_target[i] * self.inp.current_velocity[i] < 0.0]
        if stopped:
            self._reset_axes(stopped)
            self._publish(list(self.inp.current_velocity))

    def _shape(self, v: float, dof: int, pure_rotation: bool) -> float:
        if abs(v) < self.deadzone:
            return 0.0
        mag = min(abs(v), self.max_speed[dof])
        boost = self.raise_min_linear if dof != ANG else (pure_rotation or self.raise_min_angular_moving)
        if boost:
            mag = min(self.max_speed[dof], max(mag, self.min_speed[dof]))
        return math.copysign(mag, v)

    def _on_timer(self):
        expired = (self._last_cmd_time is None or
                   (self.get_clock().now()-self._last_cmd_time).nanoseconds/1e9 > self.watchdog_timeout)
        target = [0.0, 0.0, 0.0] if expired else list(self._raw_target)
        stopped = [i for i, v in enumerate(target) if v == 0.0]
        self._reset_axes(stopped)
        if len(stopped) == 3:
            self._publish([0.0, 0.0, 0.0])
            return
        self.inp.target_velocity = target
        self.inp.target_acceleration = [0.0, 0.0, 0.0]
        res = self.otg.update(self.inp, self.out)
        if res not in (Result.Working, Result.Finished):
            self.get_logger().error(f"[cmd_vel] Ruckig error {res}; commanding zero", throttle_duration_sec=1.)
            self._raw_target = [0.0, 0.0, 0.0]
            self._reset_axes(range(3))
            self._publish([0.0, 0.0, 0.0])
            return
        new_v = list(self.out.new_velocity)
        new_a = list(self.out.new_acceleration)
        for i in stopped:
            new_v[i] = new_a[i] = 0.0
        self.inp.current_velocity = new_v
        self.inp.current_acceleration = new_a
        self._publish(new_v)

    def _publish(self, v):
        msg = McLocomotionVelocity()
        msg.header = MessageHeader()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.source = self.source_name
        msg.forward_velocity = float(v[FWD])
        msg.lateral_velocity = float(v[LAT])
        msg.angular_velocity = float(v[ANG])
        self.pub.publish(msg)
        # velocity actually sent to MC (logged only while moving, throttled to 1s) -- compare against the raw nav2 /cmd_vel to see how much it was clamped
        if any(abs(x) > self.deadzone for x in v):
            self.get_logger().info(
                f"[cmd_vel] sent to MC: fwd={v[FWD]:.3f} lat={v[LAT]:.3f} ang={v[ANG]:.3f} m/s|rad/s "
                f"(post-clamp target fwd={self._raw_target[FWD]:.3f} ang={self._raw_target[ANG]:.3f}; "
                f"limit max_ang={self.max_speed[ANG]:.2f})",
                throttle_duration_sec=1.0)

    def stop_now(self):
        """Send one zero-velocity frame before exiting."""
        try:
            self._publish([0.0, 0.0, 0.0])
        except Exception:
            pass


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = CmdVelBridge()
        rclpy.spin(node)
    except (KeyboardInterrupt, RuntimeError):
        pass
    finally:
        if node is not None:
            node.stop_now()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
