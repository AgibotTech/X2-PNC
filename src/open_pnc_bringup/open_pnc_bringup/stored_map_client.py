"""Asynchronous adapter for the SLAM.md GetStoredMap interfaces."""
import time

from .map_codec import service_map


class StoredMapClient:
    def __init__(self, node, callback, map_id, map_name, timeout,
                 free_bgr, obstacle_bgr):
        from aimdk_msgs.srv import GetStoredMap, GetStoredMapByName
        self.node, self.callback = node, callback
        self.id_type, self.name_type = GetStoredMap, GetStoredMapByName
        self.by_id = node.create_client(GetStoredMap, '/aimdk_5Fmsgs/srv/GetStoredMap')
        self.by_name = node.create_client(GetStoredMapByName, '/aimdk_5Fmsgs/srv/GetStoredMapByName')
        self.map_id = int(map_id) if map_id else None
        self.map_name = map_name
        if (self.map_id is None) == (not bool(map_name)):
            raise ValueError('Provide exactly one of map_id/map_name')
        self.free_bgr, self.obstacle_bgr = free_bgr, obstacle_bgr
        self.deadline = time.monotonic() + timeout
        self.future = None
        self.sent = 0.0
        self.done = False
        self.timer = node.create_timer(0.25, self.tick)

    def tick(self):
        if self.done:
            return
        now = time.monotonic()
        if now >= self.deadline:
            raise RuntimeError('Timed out fetching the selected SLAM map; check map ID/name and map services')
        if self.future is not None:
            if not self.future.done():
                if now - self.sent > 5.0:
                    self.future.cancel()
                    self.future = None
                    self.node.get_logger().warning('Map request timed out; retrying within map_service_timeout')
                return
            response = self.future.result()
            self.future = None
            if response is None:
                raise RuntimeError('SLAM map service returned no response')
            if int(response.code) != 0:
                raise RuntimeError('SLAM map service rejected the selected map: code=' + str(response.code))
            try:
                data = service_map(response, self.free_bgr, self.obstacle_bgr)
            except ValueError:
                if self.map_id is None:
                    # ByName lacks PNG bytes: resolve its ID, then use GetStoredMap.
                    self.map_id = int(response.map_id)
                    self.node.get_logger().info('Fetching map PNG/data by resolved ID ' + str(self.map_id))
                    return
                raise
            self.callback(data)
            self.done = True
            self.timer.cancel()
            self.node.get_logger().info('Selected SLAM map received via service')
            return
        client = self.by_id if self.map_id is not None else self.by_name
        if not client.service_is_ready():
            return
        request = self.id_type.Request() if self.map_id is not None else self.name_type.Request()
        request.header.stamp = self.node.get_clock().now().to_msg()
        if self.map_id is not None:
            request.map_id = self.map_id
        else:
            request.map_name = self.map_name
        self.future = client.call_async(request)
        self.sent = now
