"""Receive only required TF ancestors; retain the deployed raw-CDR optimization."""
import struct
from geometry_msgs.msg import TransformStamped
from tf2_msgs.msg import TFMessage
from tf2_ros import TransformListener

class MapTransformListener(TransformListener):
    """Keep dynamic ancestors of the map/input frames, not every robot joint.

    Parent relationships are learned from TF, so no camera_init/odom topology
    is hard-coded. Static transforms remain available in full.
    """
    def __init__(self, buffer, node, target_frame, **kwargs):
        self.target_frame = target_frame
        self.source_frame = 'base_link'
        self.parents = {}
        super().__init__(buffer, node, **kwargs)
        # Receive serialized /tf: normal ROS conversion eagerly constructs every
        # joint TransformStamped before a Python callback can discard it.
        node.destroy_subscription(self.tf_sub)
        self.tf_sub = node.create_subscription(
            TFMessage, '/tf', self.raw_callback, kwargs.get('qos'),
            callback_group=self.group, raw=True)

    def _needed_frames(self):
        needed = set()
        for frame in (self.target_frame, self.source_frame):
            visited = set()
            while frame and frame not in visited:
                visited.add(frame)
                needed.add(frame)
                frame = self.parents.get(frame)
        return needed

    def raw_callback(self, data):
        # Most /tf packets contain only arm/leg joints. The CDR string's null
        # terminator allows a cheap conservative rejection before parsing them.
        # Unknown ancestors are learned from packets naming an already needed
        # child and picked up on their next publication.
        if not any((name.encode('utf-8')+b'\0') in data
                   for name in self._needed_frames()):
            return
        try:
            # Standard ROS 2 CDR encapsulation; alignment is relative to its
            # four-byte header. Static TF uses the normal ROS decoder below.
            representation = int.from_bytes(data[:2], 'big')
            if representation not in (0, 1):
                raise ValueError('unsupported TF CDR representation')
            endian = '<' if representation == 1 else '>'
            offset = 4
            def uint32():
                nonlocal offset
                offset += (-(offset-4)) % 4
                value = struct.unpack_from(endian+'I', data, offset)[0]
                offset += 4
                return value
            def string():
                nonlocal offset
                length = uint32()
                if length < 1 or offset+length > len(data):
                    raise ValueError('invalid TF CDR string')
                value = data[offset:offset+length-1].decode('utf-8')
                offset += length
                return value
            count = uint32()
            if count > len(data)//72:
                raise ValueError('invalid TF CDR transform count')
            entries = []
            for _ in range(count):
                seconds, nanos = uint32(), uint32()
                if seconds >= 2**31:
                    seconds -= 2**32
                parent, child = string(), string()
                self.parents[child] = parent
                offset += (-(offset-4)) % 8
                if offset+56 > len(data):
                    raise ValueError('truncated TF CDR transform')
                entries.append((parent, child, seconds, nanos, offset))
                offset += 56
            needed = set()
            for frame in (self.target_frame, self.source_frame):
                visited = set()
                while frame and frame not in visited:
                    visited.add(frame)
                    needed.add(frame)
                    frame = self.parents.get(frame)
            for parent, child, seconds, nanos, position in entries:
                if child not in needed:
                    continue
                x, y, z, qx, qy, qz, qw = struct.unpack_from(endian+'7d', data, position)
                transform = TransformStamped()
                transform.header.frame_id = parent
                transform.child_frame_id = child
                transform.header.stamp.sec = seconds
                transform.header.stamp.nanosec = nanos
                t, q = transform.transform.translation, transform.transform.rotation
                t.x, t.y, t.z = x, y, z
                q.x, q.y, q.z, q.w = qx, qy, qz, qw
                self.buffer.set_transform(transform, 'default_authority')
        except (ValueError, struct.error, UnicodeDecodeError) as exc:
            self.node.get_logger().warning(
                f'Cannot decode navigation TF: {exc}', throttle_duration_sec=5.)

    def callback(self, data):
        for transform in data.transforms:
            self.parents[transform.child_frame_id] = transform.header.frame_id
        needed = set()
        for frame in (self.target_frame, self.source_frame):
            visited = set()
            while frame and frame not in visited:
                visited.add(frame)
                needed.add(frame)
                frame = self.parents.get(frame)
        for transform in data.transforms:
            if transform.child_frame_id in needed:
                self.buffer.set_transform(transform, 'default_authority')

    def static_callback(self, data):
        for transform in data.transforms:
            self.parents[transform.child_frame_id] = transform.header.frame_id
        super().static_callback(data)


