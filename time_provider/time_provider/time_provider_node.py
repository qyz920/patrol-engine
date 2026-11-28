"""时间提供者节点。

发布 TimeOfDay 话题，提供 QueryTime 服务。
通过定期调用 /ntp_sync/sync_ntp 获取 NTP 偏差，输出校准后的时间。
"""

import datetime

import rclpy
from rclpy.node import Node
from std_msgs.msg import Empty

from patrol_interfaces.msg import TimeOfDay
from patrol_interfaces.srv import QueryTime, SyncNTP


class TimeProvider(Node):
    # NTP 偏差更新间隔（秒）
    NTP_UPDATE_INTERVAL = 60.0

    def __init__(self):
        super().__init__('time_provider')
        self._offset_sec = 0.0
        self._last_time = TimeOfDay()

        self._pub = self.create_publisher(TimeOfDay, '~/current_time', 10)
        self._timer = self.create_timer(1.0, self._timer_cb)
        self.create_service(QueryTime, '~/query_time', self._query_time_cb)

        # 心跳：供 status_monitor 判活
        self._hb_pub = self.create_publisher(Empty, '~/heartbeat', 10)
        self.create_timer(1.0, lambda: self._hb_pub.publish(Empty()))

        # NTP 偏差更新
        self._ntp_client = self.create_client(SyncNTP, '/ntp_sync/sync_ntp')
        self._ntp_timer = self.create_timer(
            self.NTP_UPDATE_INTERVAL, self._update_ntp_offset)
        self._update_ntp_offset()
        self.get_logger().info('TimeProvider started')

    def _update_ntp_offset(self):
        """异步调用 ntp_sync 服务更新偏差。"""
        if not self._ntp_client.service_is_ready():
            return
        req = SyncNTP.Request()
        future = self._ntp_client.call_async(req)
        future.add_done_callback(self._ntp_done_cb)

    def _ntp_done_cb(self, future):
        try:
            resp = future.result()
            if resp.success:
                self._offset_sec = float(resp.corrected_time.offset_sec)
                self.get_logger().info(
                    f'NTP offset updated: {self._offset_sec:.3f}s')
        except Exception as e:
            self.get_logger().warn(f'NTP update failed: {e}')

    def _timer_cb(self):
        now = datetime.datetime.now()
        if self._offset_sec != 0.0:
            now = now + datetime.timedelta(seconds=self._offset_sec)
        msg = TimeOfDay()
        msg.stamp = self.get_clock().now().to_msg()
        msg.hour = now.hour
        msg.minute = now.minute
        msg.is_daytime = 6 <= now.hour < 18
        msg.time_source = 'ntp' if self._offset_sec != 0.0 else 'local'
        msg.offset_sec = self._offset_sec
        self._last_time = msg
        self._pub.publish(msg)

    def _query_time_cb(self, request, response):
        response.time_info = self._last_time
        response.success = True
        return response


def main(args=None):
    rclpy.init(args=args)
    node = TimeProvider()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()


if __name__ == '__main__':
    main()
