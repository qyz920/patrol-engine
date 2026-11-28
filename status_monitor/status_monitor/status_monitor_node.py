"""节点状态监控（修正4：心跳 + 生命周期 get_state 查询）。

对生命周期节点调用 GetState 服务查真实状态，对普通节点订阅心跳判活。
定期发布 StatusList 话题。
"""

import time

import rclpy
from rclpy.node import Node
from lifecycle_msgs.srv import GetState
from patrol_interfaces.msg import NodeStatusItem, StatusList
from std_msgs.msg import Empty


class StatusMonitor(Node):
    def __init__(self):
        super().__init__('status_monitor')
        self.declare_parameter('lifecycle_nodes', [])
        self.declare_parameter('heartbeat_nodes',
                               ['time_provider', 'patrol_engine', 'ntp_sync'])
        self.declare_parameter('heartbeat_timeout_sec', 5.0)

        self.lifecycle_nodes = list(self.get_parameter('lifecycle_nodes').value)
        self.heartbeat_nodes = list(self.get_parameter('heartbeat_nodes').value)
        self.timeout_sec = self.get_parameter('heartbeat_timeout_sec').value

        self.last_heartbeat = {n: time.monotonic() for n in self.heartbeat_nodes}
        for n in self.heartbeat_nodes:
            self.create_subscription(
                Empty, f'/{n}/heartbeat',
                lambda msg, n=n: self._heartbeat_cb(n), 10
            )

        self.state_clients = {
            n: self.create_client(GetState, f'/{n}/get_state')
            for n in self.lifecycle_nodes
        }

        self.pub = self.create_publisher(StatusList, '~/status_list', 10)
        self.timer = self.create_timer(2.0, self._check_and_publish)
        self.get_logger().info(
            f'StatusMonitor ready: lifecycle={self.lifecycle_nodes}, '
            f'heartbeat={self.heartbeat_nodes}'
        )

    def _heartbeat_cb(self, node_name):
        self.last_heartbeat[node_name] = time.monotonic()

    def _check_and_publish(self):
        msg = StatusList()
        now_mono = time.monotonic()

        for n, last_t in self.last_heartbeat.items():
            item = NodeStatusItem()
            item.node_name = n
            item.is_alive = (now_mono - last_t) < self.timeout_sec
            item.lifecycle_state = 'active' if item.is_alive else 'dead'
            msg.nodes.append(item)

        for n, client in self.state_clients.items():
            item = NodeStatusItem()
            item.node_name = n
            if client.service_is_ready():
                req = GetState.Request()
                future = client.call_async(req)
                rclpy.spin_until_future_complete(self, future, timeout_sec=0.5)
                if future.result() is not None:
                    state_id = future.result().current_state.id
                    state_map = {
                        0: 'unknown', 1: 'unconfigured',
                        2: 'inactive', 3: 'active'
                    }
                    item.lifecycle_state = state_map.get(state_id, 'unknown')
                    item.is_alive = state_id == 3
                else:
                    item.lifecycle_state = 'unresponsive'
                    item.is_alive = False
            else:
                item.lifecycle_state = 'unavailable'
                item.is_alive = False
            msg.nodes.append(item)

        self.pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = StatusMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()


if __name__ == '__main__':
    main()
