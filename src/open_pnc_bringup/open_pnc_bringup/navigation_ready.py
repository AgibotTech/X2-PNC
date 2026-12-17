"""Exit successfully only after a valid map and a live localization TF arrive."""
import time

import rclpy
from rclpy.node import Node
from rclpy.time import Time
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from nav_msgs.msg import OccupancyGrid
from tf2_ros import Buffer, TransformListener, TransformException


class NavigationReady(Node):
    def __init__(self):
        super().__init__('navigation_ready')
        for name, value in dict(map_topic='/open_pnc/static_map', global_frame='map',
                                robot_base_frame='body_zup', timeout=60.0).items():
            self.declare_parameter(name, value)
        self.map_ready = False
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.sub = self.create_subscription(
            OccupancyGrid, self.get_parameter('map_topic').value, self.on_map,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def on_map(self, msg):
        self.map_ready = (
            msg.header.frame_id == self.get_parameter('global_frame').value and
            msg.info.width > 0 and msg.info.height > 0 and msg.info.resolution > 0 and
            len(msg.data) == msg.info.width*msg.info.height)

    def ready(self):
        if not self.map_ready:
            return False
        try:
            transform = self.buffer.lookup_transform(
                self.get_parameter('global_frame').value,
                self.get_parameter('robot_base_frame').value, Time())
            stamp = Time.from_msg(transform.header.stamp).nanoseconds
            age = (self.get_clock().now().nanoseconds-stamp)*1e-9
            return stamp > 0 and -.1 <= age <= 1.0
        except TransformException:
            return False


def main():
    rclpy.init()
    node = NavigationReady()
    try:
        timeout = float(node.get_parameter('timeout').value)
        if timeout <= 0:
            raise ValueError('readiness_timeout must be positive')
        deadline = time.monotonic()+timeout
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.1)
            if node.ready():
                node.get_logger().info('Selected map and localization TF are ready')
                return
        raise RuntimeError('Navigation inputs not ready: selected map or live localization TF is missing')
    except KeyboardInterrupt:
        pass
    finally:
        node.listener.unregister()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
