#!/usr/bin/env python3
"""Fuse known FFS cells over the selected map until observations expire."""
import math
import time

import numpy as np
import rclpy
from rclpy.duration import Duration
from rclpy.time import Time
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from tf2_ros import Buffer, TransformException
from nav_msgs.msg import OccupancyGrid

from .grid_projection import project_cells, rotation_matrix
from .static_map_bridge import StaticMapBridge, run_node
from .tf_listener import MapTransformListener


def quaternion(q):
    return [q.x, q.y, q.z, q.w]


class FfsMapBridge(StaticMapBridge):
    def __init__(self):
        super().__init__()
        for name, value in dict(occupancy_topic='/open_perception/occupancy_grid',
                                memory_sec=2.0, grid_max_age=2.0,
                                max_tf_age=1.0, merge_rate=5.0).items():
            self.declare_parameter(name, value)
        self.memory_sec = float(self.get_parameter('memory_sec').value)
        self.grid_max_age = float(self.get_parameter('grid_max_age').value)
        self.max_tf_age = float(self.get_parameter('max_tf_age').value)
        self.merge_rate = float(self.get_parameter('merge_rate').value)
        if any(not math.isfinite(x) or x <= 0 for x in
               (self.memory_sec, self.grid_max_age, self.max_tf_age, self.merge_rate)):
            raise ValueError('FFS memory/timeout/rate parameters must be positive')
        self.tf = Buffer(cache_time=Duration(seconds=15))
        self._tf_node = rclpy.create_node('ffs_navigation_latest_tf', use_global_arguments=False)
        self.listener = MapTransformListener(
            self.tf, self._tf_node, self.frame_id, spin_thread=True,
            qos=QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT))
        self.listener.source_frame = self.get_parameter('robot_base_frame').value
        self.pending = []
        self.last_stamp_ns = -1
        self.last_report = 0.0
        self.applied = 0
        self.live_until = 0.0
        self.dirty = False
        self.ffs_sub = self.create_subscription(
            OccupancyGrid, self.get_parameter('occupancy_topic').value, self.receive,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT,
                       durability=DurabilityPolicy.VOLATILE))

    def start(self):
        self.create_timer(1.0 / self.merge_rate, self.tick)
        self.get_logger().info('FFS occupancy -> latest TF -> map; known cells override static walls; ROI updates and expiry; lidar layer off')
        return super().start()

    def on_new_map(self, data):
        super().on_new_map(data)
        self.mem = np.full_like(self._base, -1)
        self.seen = np.full(self._base.shape, -np.inf, np.float64)
        self.merged = self._base.copy()
        self.active = np.empty(0, dtype=np.int64)
        self.active_mask = np.zeros(self._base.size, dtype=bool)
        self.dirty = False
        self.pending.clear()
        self.last_stamp_ns = -1

    def reset_memory(self):
        flat, base = self.merged.reshape(-1), self._base.reshape(-1)
        self.dirty |= bool(np.any(flat[self.active] != base[self.active]))
        flat[self.active] = base[self.active]
        self.mem.reshape(-1)[self.active] = -1
        self.seen.reshape(-1)[self.active] = -np.inf
        self.active_mask[self.active] = False
        self.active = np.empty(0, dtype=np.int64)
        self.last_stamp_ns = -1

    def receive(self, msg):
        ns = Time.from_msg(msg.header.stamp).nanoseconds
        if ns <= 0:
            return
        if msg.header.frame_id:
            self.listener.source_frame = msg.header.frame_id
        if ns < self.last_stamp_ns and self._base is not None:
            self.reset_memory()
            self.pending.clear()
        if ns != self.last_stamp_ns:
            self.pending = [msg]

    def apply(self, msg):
        stamp = Time.from_msg(msg.header.stamp)
        age = (self.get_clock().now()-stamp).nanoseconds*1e-9
        if age < -.1 or age > self.grid_max_age:
            return True
        w, h, res = msg.info.width, msg.info.height, msg.info.resolution
        if w <= 0 or h <= 0 or res <= 0 or len(msg.data) != w*h or not msg.header.frame_id:
            raise ValueError('Invalid FFS occupancy metadata')
        pose = msg.info.origin
        origin = np.array([pose.position.x, pose.position.y, pose.position.z])
        rot = rotation_matrix(quaternion(pose.orientation))
        tf_age_ms = 0.0
        if msg.header.frame_id != self.frame_id:
            transform = self.tf.lookup_transform(self.frame_id, msg.header.frame_id, Time())
            tf_age = (self.get_clock().now().nanoseconds -
                      Time.from_msg(transform.header.stamp).nanoseconds)*1e-9
            if tf_age < -.1 or tf_age > self.max_tf_age:
                raise ValueError(f'FFS transform is stale: {tf_age:.3f}s')
            tf_age_ms = tf_age * 1000
            rotation = rotation_matrix(quaternion(transform.transform.rotation))
            t = transform.transform.translation
            origin = rotation @ origin + [t.x, t.y, t.z]
            rot = rotation @ rot
        indices, observed = project_cells(
            self._base, np.array([self._bx, self._by]), self._base_rot, self._bres,
            np.asarray(msg.data, np.int8).reshape(h, w), origin, rot, res)
        added = indices[~self.active_mask[indices]]
        if added.size:
            self.active = np.concatenate((self.active, added))
            self.active_mask[added] = True
        self.mem.reshape(-1)[indices] = observed
        self.seen.reshape(-1)[indices] = time.monotonic()-max(age, 0.)
        flat = self.merged.reshape(-1)
        self.dirty |= bool(np.any(flat[indices] != observed))
        flat[indices] = observed
        self.live_until = time.monotonic()+max(0., self.grid_max_age-age)
        self.last_stamp_ns = stamp.nanoseconds
        self.applied += 1
        now = time.monotonic()
        if now-self.last_report >= 10.:
            self.last_report = now
            self.get_logger().info(
                f'FFS fused frames={self.applied} frame={msg.header.frame_id} '
                f'age={age*1000:.0f}ms tf_age={tf_age_ms:.0f}ms '
                f'source={w}x{h}@{res:.2f}m projected_cells={len(indices)}')
        return True

    def tick(self):
        if self._base is None:
            return
        if self.pending:
            try:
                if self.apply(self.pending[-1]):
                    self.pending.clear()
            except TransformException as exc:
                self.get_logger().warning(f'Latest FFS TF unavailable: {exc}', throttle_duration_sec=5.)
            except ValueError as exc:
                self.pending.clear()
                self.get_logger().error(str(exc), throttle_duration_sec=5.)
        now = time.monotonic()
        if self.active.size:
            expired = (now-self.seen.reshape(-1)[self.active]) > self.memory_sec
            indices = self.active[expired]
            if indices.size:
                flat, base = self.merged.reshape(-1), self._base.reshape(-1)
                self.dirty |= bool(np.any(flat[indices] != base[indices]))
                flat[indices] = base[indices]
                self.mem.reshape(-1)[indices] = -1
                self.seen.reshape(-1)[indices] = -np.inf
                self.active_mask[indices] = False
                self.active = self.active[~expired]
        if self.dirty:
            self.pub.publish(self._make_msg(self.merged))
            self.dirty = False
        if now > self.live_until and now-self.last_report >= 10.:
            self.last_report = now
            self.get_logger().warning('No fresh FFS occupancy: expired overlay falls back to static map')

    def destroy_node(self):
        self.listener.unregister()
        self.listener.executor.shutdown(timeout_sec=2.0)
        self.listener.dedicated_listener_thread.join(timeout=2.0)
        self._tf_node.destroy_node()
        return super().destroy_node()


def main():
    run_node(FfsMapBridge)
