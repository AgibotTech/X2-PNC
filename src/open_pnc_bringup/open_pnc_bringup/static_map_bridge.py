#!/usr/bin/env python3
"""Publish one selected file/service map with reliable transient-local QoS."""
from array import array
import math

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from nav_msgs.msg import OccupancyGrid

from .map_codec import file_map
from .stored_map_client import StoredMapClient


class StaticMapBridge(Node):
    def __init__(self):
        super().__init__('static_map_bridge')
        defaults = dict(map_source='file', map_path='', map_id='', map_name='',
                        map_topic='/open_pnc/static_map', frame_id='map',
                        origin_top_left=False, map_service_timeout=30.0,
                        robot_base_frame='body_zup',
                        png_free_bgr=[241, 229, 224], png_obstacle_bgr=[189, 166, 157])
        for name, value in defaults.items():
            self.declare_parameter(name, value)
        self.map_topic = self.get_parameter('map_topic').value
        self.frame_id = self.get_parameter('frame_id').value
        self.pub = self.create_publisher(
            OccupancyGrid, self.map_topic,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self._base = None
        self._map_msg = None
        self._origin = None
        self.map_client = None

    def start(self):
        source = self.get_parameter('map_source').value
        if source == 'file':
            self.on_new_map(file_map(self.get_parameter('map_path').value,
                                    self.get_parameter('origin_top_left').value))
        elif source == 'service':
            timeout = float(self.get_parameter('map_service_timeout').value)
            if not math.isfinite(timeout) or timeout <= 0:
                raise ValueError('map_service_timeout must be positive')
            self.map_client = StoredMapClient(
                self, self.on_new_map, self.get_parameter('map_id').value,
                self.get_parameter('map_name').value, timeout,
                self.get_parameter('png_free_bgr').value,
                self.get_parameter('png_obstacle_bgr').value)
        else:
            raise ValueError('Unknown map_source: ' + str(source))
        return True

    def on_new_map(self, data):
        self._base = data.values
        self._bh, self._bw = data.values.shape
        self._bres = data.resolution
        self._origin = data.origin
        self._bx, self._by = data.origin[:2]
        qx, qy, qz, qw = data.origin[3:]
        if abs(qx) > 1e-5 or abs(qy) > 1e-5:
            raise ValueError('A global OccupancyGrid origin must be yaw-only')
        yaw = 2.0 * math.atan2(qz, qw)
        self._base_rot = np.array([[math.cos(yaw), -math.sin(yaw)],
                                   [math.sin(yaw), math.cos(yaw)]])
        self._map_msg = None
        self.pub.publish(self._make_msg(self._base))
        self.get_logger().info(
            f'Base map ready: {self._bw}x{self._bh}@{self._bres:.3f}m '
            f'origin=({self._bx:.3f},{self._by:.3f}) frame={self.frame_id}')

    def _make_msg(self, values):
        if self._map_msg is None:
            msg = OccupancyGrid()
            msg.header.frame_id = self.frame_id
            msg.info.map_load_time = self.get_clock().now().to_msg()
            msg.info.resolution = self._bres
            msg.info.width, msg.info.height = self._bw, self._bh
            p, q = msg.info.origin.position, msg.info.origin.orientation
            p.x, p.y, p.z, q.x, q.y, q.z, q.w = self._origin
            self._map_msg = msg
        msg = self._map_msg
        msg.header.stamp = self.get_clock().now().to_msg()
        payload = array('b')
        payload.frombytes(np.ascontiguousarray(values, dtype=np.int8).tobytes())
        msg.data = payload
        return msg


def run_node(node_type):
    rclpy.init()
    node = None
    try:
        node = node_type()
        if node.start():
            rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        if node is not None:
            node.get_logger().fatal(str(exc))
        raise
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def main():
    run_node(StaticMapBridge)
