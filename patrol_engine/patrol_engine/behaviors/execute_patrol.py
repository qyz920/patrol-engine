"""动作节点：通过 slam_controller 的 NavigateToPoi 驱动真实机器人执行巡逻。

从黑板读取巡检点列表，逐个发送导航目标到 /slam_controller/navigate_to_poi，
每个点到达后执行该点对应的动作类型（inspect / take_photo / park）。
"""

import json
import time

import py_trees
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from std_msgs.msg import String

from slam_controller.action import GoHome, NavigateToPoi


class ExecutePatrolAction(py_trees.behaviour.Behaviour):
    def __init__(self, name='ExecutePatrol', route_id='default',
                 duration=300.0, patrol_points=None):
        """
        patrol_points: list[dict]
            每个 dict 包含 id, name, x, y, action_type。
            其中 name 必须与机器人底盘注册的 POI 名称一致。
        """
        super().__init__(name)
        self.route_id = route_id
        self.duration = duration
        self.patrol_points = patrol_points or []

        self._node = None
        self._nav_client = None
        self._goal_handle = None
        self._result_future = None
        self._speech_pub = None
        self._go_home_client = None

        # 内部状态机
        self._current_idx = 0          # 当前正在去的点位下标
        self._phase = 'idle'           # idle | navigating | acting | done
        self._start_time = 0.0

        self.blackboard = self.attach_blackboard_client(name=name)
        self.blackboard.register_key(
            key='patrol_elapsed', access=py_trees.common.Access.WRITE)
        self.blackboard.register_key(
            key='patrol_remaining', access=py_trees.common.Access.WRITE)
        self.blackboard.register_key(
            key='patrol_running', access=py_trees.common.Access.WRITE)
        self.blackboard.register_key(
            key='patrol_current_point', access=py_trees.common.Access.WRITE)

    def setup(self, **kwargs):
        """由行为树框架调用，传入 ROS2 node 引用。"""
        self._node = kwargs.get('node')
        if self._node:
            self._nav_client = ActionClient(
                self._node, NavigateToPoi, '/slam_controller/navigate_to_poi')
            self._go_home_client = ActionClient(
                self._node, GoHome, '/slam_controller/go_home')
            self._speech_pub = self._node.create_publisher(
                String, '/speechnode/input', 10)

    def initialise(self):
        """每次行为树 tick 进入该节点时重置。"""
        self._current_idx = 0
        self._phase = 'navigating'
        self._start_time = time.monotonic()

        self.blackboard.patrol_running = True
        self.blackboard.patrol_elapsed = 0.0
        self.blackboard.patrol_remaining = self.duration
        self.blackboard.patrol_current_point = -1

        if not self._nav_client:
            self.logger.error('NavigateToPoi client not available (setup not called?)')
            self._phase = 'done'
            return

        if not self.patrol_points:
            self.logger.warning(f'No patrol points for route {self.route_id}')
            self._phase = 'done'
            return

        self.logger.info(
            f'Patrol started: route={self.route_id}, '
            f'{len(self.patrol_points)} points')
        self._send_nav_goal(self.patrol_points[0])

    # ── 导航流程 ──────────────────────────────────────────────

    def _send_nav_goal(self, point):
        """发送导航目标到 slam_controller。"""
        if not self._nav_client.wait_for_server(timeout_sec=2.0):
            self.logger.warning(
                f'NavigateToPoi server not available, '
                f'skipping point "{point["name"]}"')
            self._on_point_skipped()
            return

        goal = NavigateToPoi.Goal()
        goal.poi_name = point['name']
        goal.speed_ratio = 0.5          # 默认速度 50%
        goal.timeout.sec = 120          # 单点超时 2 分钟
        goal.timeout.nanosec = 0

        self.logger.info(
            f'Navigating to [{self._current_idx}/{len(self.patrol_points)}] '
            f'{point["name"]} ({point["x"]}, {point["y"]})')
        self.blackboard.patrol_current_point = self._current_idx

        send_future = self._nav_client.send_goal_async(
            goal, feedback_callback=self._nav_feedback_cb)
        send_future.add_done_callback(self._nav_goal_cb)

    def _nav_goal_cb(self, future):
        """导航目标是否被接受。"""
        self._goal_handle = future.result()
        if not self._goal_handle.accepted:
            self.logger.warning(
                f'Nav goal rejected for point '
                f'"{self.patrol_points[self._current_idx]["name"]}"')
            self._on_point_skipped()
            return
        # 异步等待最终结果
        self._result_future = self._goal_handle.get_result_async()
        self._result_future.add_done_callback(self._nav_result_cb)

    def _nav_feedback_cb(self, feedback_msg):
        """导航进度反馈（暂不处理，可扩展用于 ETA 更新）。"""
        pass

    def _nav_result_cb(self, future):
        """导航完成（成功/失败/取消）。"""
        result = future.result().result
        point = self.patrol_points[self._current_idx]

        if result.result.error_code == 0:  # NONE = 成功
            self.logger.info(f'Reached point "{point["name"]}" ✓')
            self._phase = 'acting'
        else:
            self.logger.warning(
                f'Nav to "{point["name"]}" failed: '
                f'{result.result.message} '
                f'(code={result.result.error_code}), skipping')
            self._on_point_skipped()

    def _on_point_skipped(self):
        """跳过当前点，进入下一个。"""
        self._current_idx += 1
        if self._current_idx >= len(self.patrol_points):
            self._phase = 'done'
        else:
            self._phase = 'navigating'
            self._send_nav_goal(self.patrol_points[self._current_idx])

    # ── 主循环（被行为树以 0.5s 间隔调用） ─────────────────────

    def update(self):
        elapsed = time.monotonic() - self._start_time
        remaining = max(0.0, self.duration - elapsed)
        self.blackboard.patrol_elapsed = elapsed
        self.blackboard.patrol_remaining = remaining

        if self._phase == 'done':
            self.blackboard.patrol_running = False
            self.blackboard.patrol_current_point = -1
            self.logger.info(
                f'Patrol {self.route_id} finished, '
                f'{len(self.patrol_points)} points visited, '
                f'elapsed={elapsed:.0f}s')
            return py_trees.common.Status.SUCCESS

        if self._phase == 'acting':
            # 到达一个点，执行对应的动作
            point = self.patrol_points[self._current_idx]
            self._execute_point_action(point)
            # 进入下一个点
            self._current_idx += 1
            if self._current_idx >= len(self.patrol_points):
                self._phase = 'done'
            else:
                self._phase = 'navigating'
                self._send_nav_goal(self.patrol_points[self._current_idx])

        return py_trees.common.Status.RUNNING

    # ── 巡检点动作执行（对接实际硬件） ─────────────────────────

    def _say(self, text):
        """语音播报（通过 speech_node）。"""
        if self._speech_pub is None:
            return
        msg = String()
        msg.data = json.dumps({
            'cmd': 'play',
            'text': text,
            'priority': 0,
        })
        self._speech_pub.publish(msg)
        self.logger.info(f'Speech: {text}')

    def _execute_point_action(self, point):
        """
        到达巡检点后执行对应的硬件动作。

        action_type 含义：
          - inspect   : 巡检/检查（语音播报 + 传感器扫描桩代码）
          - take_photo: 拍照（语音播报 + 相机触发桩代码）
          - park      : 归位停车（调用 slam_controller go_home）
        """
        action = point['action_type']
        name = point['name']
        self.logger.info(f'Executing "{action}" at "{name}"')

        # 每个动作先播报到站语音
        self._say(f'已到达{name}')

        if action == 'inspect':
            # ── 巡检检查 ──────────────────────────────────────
            self._say(f'开始巡检{name}')
            # 调用上肢控制器执行"环视"动作（让机器人左右看看）
            try:
                call = self._node.create_client(
                    'upper_body_controller_interfaces/srv/StartAction',
                    '/start_action')
                if call.wait_for_service(timeout_sec=0.5):
                    req = (
                        'upper_body_controller_interfaces.srv.StartAction.'
                        'Request()')
                    # 此处需要实际的 service 调用
                    # self._say('环视中...')
            except Exception:
                pass
            # TODO: 实际巡检设备——根据机器人搭载的传感器决定
            # 例如：
            #   - 调用温度传感器: /temperature/read 服务
            #   - 调用气体检测仪: /gas_detector/read 服务
            #   - 检查 WiFi 信号: netwatcher 话题

        elif action == 'take_photo':
            # ── 拍照 ──────────────────────────────────────────
            self._say('正在拍照')
            # TODO: 对接实际相机服务
            # workspace 里没有相机模块，需根据实际硬件补充。
            # 典型方式（选一种）：
            #   方案 A: 调用自定义相机服务
            #     req = CameraCapture.Request()
            #     client = self._node.create_client(
            #         CameraCapture, '/camera/capture')
            #     client.call_async(req)
            #
            #   方案 B: 触发话题
            #     trigger = std_msgs.msg.Empty()
            #     self._trigger_pub.publish(trigger)
            #
            #   方案 C: 读取 /camera/image_raw 保存一帧
            #     订阅一次 Image 消息，写入 /data/photos/ 目录
            pass

        elif action == 'park':
            # ── 归位停车 ──────────────────────────────────────
            self._say('巡逻完成，正在归位')
            if self._go_home_client is not None:
                goal = GoHome.Goal()
                goal.timeout.sec = 120
                self._go_home_client.wait_for_server(timeout_sec=2.0)
                self._go_home_client.send_goal_async(goal)
                self.logger.info('GoHome goal sent to slam_controller')
            else:
                self.logger.warning('GoHome client not available')

        else:
            self.logger.warn(f'Unknown action type: {action}')
