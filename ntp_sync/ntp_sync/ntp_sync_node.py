"""NTP 校时节点。

提供服务 /ntp_sync/sync_ntp，定时主动测量 NTP 偏差并返回给调用方。
每次测量成功后同时用 `date -s` 校准系统时钟。
"""

import ntplib
import rclpy
from rclpy.node import Node
from std_msgs.msg import Empty

from patrol_interfaces.msg import TimeOfDay
from patrol_interfaces.srv import SyncNTP


class NTPSync(Node):
    # 自动校时间隔（秒）：每 10 分钟主动测量一次
    AUTO_SYNC_INTERVAL = 600.0

    def __init__(self):
        super().__init__('ntp_sync')
        self.declare_parameter('ntp_server', 'ntp.aliyun.com')
        self.declare_parameter('timeout_sec', 5.0)
        # 全局服务名，其他节点（如 time_provider）可调用获取偏差
        self.srv = self.create_service(
            SyncNTP, '/ntp_sync/sync_ntp', self._sync_cb)
        # 定时主动测量
        self._timer = self.create_timer(self.AUTO_SYNC_INTERVAL, self._auto_sync)

        # 心跳：供 status_monitor 判活
        self._hb_pub = self.create_publisher(Empty, '~/heartbeat', 10)
        self.create_timer(1.0, lambda: self._hb_pub.publish(Empty()))
        self.get_logger().info(
            f'NTP sync ready, server='
            f'{self.get_parameter("ntp_server").value}'
        )

    def _measure(self, server: str) -> float:
        """执行一次 NTP 测量，返回偏差（秒）。失败抛异常。

        每次测量成功后，同时用 NTP 标准时间校准系统时钟。
        """
        import subprocess

        timeout = self.get_parameter('timeout_sec').value
        client = ntplib.NTPClient()
        resp = client.request(server, version=3, timeout=timeout)
        diff = float(resp.offset)
        # tx_time 是 NTP 服务器的发送时间戳（标准 Unix 时间戳）
        ntp_ts = int(resp.tx_time)
        self.get_logger().info(f'NTP offset={diff:.3f}s, setting system clock')

        try:
            subprocess.run(
                ['date', '-s', f'@{ntp_ts}'],
                capture_output=True, timeout=5, check=True)
            self.get_logger().info('System clock updated to NTP time')
        except subprocess.CalledProcessError as e:
            stderr = e.stderr.decode().strip()
            self.get_logger().warn(
                f'Failed to set system clock: {stderr} '
                '(may need root / sudo)')
        except FileNotFoundError:
            self.get_logger().warn(
                '"date" command not found, system clock not updated')
        return diff

    def _auto_sync(self):
        """定时器回调：主动测量，失败仅告警。"""
        server = self.get_parameter('ntp_server').value
        try:
            self._measure(server)
        except Exception as e:
            self.get_logger().warn(f'Auto NTP check failed: {e}')

    def _sync_cb(self, request, response):
        """服务回调：返回 NTP 偏差给调用方。"""
        server = (request.ntp_server if request.ntp_server
                  else self.get_parameter('ntp_server').value)
        try:
            diff = self._measure(server)
            response.success = True
            response.corrected_time = TimeOfDay()
            response.corrected_time.offset_sec = diff
            response.corrected_time.time_source = 'ntp'
        except Exception as e:
            response.success = False
            self.get_logger().warn(f'NTP sync failed: {e}')
        return response


def main(args=None):
    rclpy.init(args=args)
    node = NTPSync()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()


if __name__ == '__main__':
    main()
