"""行为树引擎节点。

订阅时间与状态话题，写入 py_trees 黑板；以固定频率 tick 行为树。
加载巡检清单配置文件，提供 GetPatrolChecklist 服务，并定时发布清单状态。
"""

import os

import py_trees
import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from std_msgs.msg import Empty

from patrol_interfaces.msg import PatrolChecklist, PatrolPoint, StatusList, TimeOfDay
from patrol_interfaces.srv import GetPatrolChecklist


class PatrolTreeEngine(Node):
    def __init__(self):
        super().__init__('patrol_engine')

        # 加载巡检清单
        self._checklist = self._load_checklist()

        # 构建行为树
        self.tree = self._build_tree()
        self.tree.setup(node=self)

        # 订阅时间与状态话题
        self.sub_time = self.create_subscription(
            TimeOfDay, '/time_provider/current_time', self._time_cb, 10)
        self.sub_status = self.create_subscription(
            StatusList, '/status_monitor/status_list', self._status_cb, 10)
        self.timer = self.create_timer(0.5, self._tick_tree)

        # 提供巡检清单查询服务
        self.create_service(
            GetPatrolChecklist, '~/get_checklist', self._get_checklist_cb)
        # 定时发布巡检清单状态
        self._checklist_pub = self.create_publisher(
            PatrolChecklist, '~/checklist', 10)
        self.create_timer(2.0, self._publish_checklist)

        # 心跳：供 status_monitor 判活
        self._hb_pub = self.create_publisher(Empty, '~/heartbeat', 10)
        self.create_timer(1.0, lambda: self._hb_pub.publish(Empty()))

        self.get_logger().info(
            f'PatrolTreeEngine started, tick=0.5s, '
            f'checklist={len(self._checklist)} points')

    def _load_checklist(self):
        """从 config/checklist.yaml 加载巡检清单。"""
        try:
            config_dir = os.path.join(
                get_package_share_directory('patrol_engine'), 'config')
            yaml_path = os.path.join(config_dir, 'checklist.yaml')
            with open(yaml_path, 'r') as f:
                data = yaml.safe_load(f)
            points = []
            for item in data.get('checklist', []):
                p = PatrolPoint()
                p.id = item['id']
                p.name = item['name']
                p.x = float(item['x'])
                p.y = float(item['y'])
                p.action_type = item['action_type']
                p.visited = False
                points.append(p)
            self.get_logger().info(f'Loaded {len(points)} patrol points')
            return points
        except Exception as e:
            self.get_logger().warn(f'Failed to load checklist: {e}')
            return []

    def _build_tree(self):
        """构建行为树：时段检查 → 节点在线检查 → 白天/夜间路线选择。"""
        from patrol_engine.behaviors.all_nodes_alive import AllNodesAliveCondition
        from patrol_engine.behaviors.execute_patrol import ExecutePatrolAction
        from patrol_engine.behaviors.is_daytime import IsDaytimeCondition
        from patrol_engine.behaviors.is_in_patrol_slot import \
            IsInPatrolSlotCondition

        # 将 PatrolPoint msg 转为简单 dict 供行为节点使用
        points_dict = [
            {
                'id': p.id,
                'name': p.name,
                'x': p.x,
                'y': p.y,
                'action_type': p.action_type,
            }
            for p in self._checklist
        ]
        # 预计每点耗时约 60 秒（含导航 + 动作），5 个点 ≈ 5 分钟
        route_duration = max(30.0, len(points_dict) * 60.0)

        root = py_trees.composites.Sequence(name='PatrolSequence', memory=True)
        slot_check = IsInPatrolSlotCondition(
            name='CheckPatrolSlot',
            slots=[('08:00', '08:30'), ('14:00', '14:30')])
        nodes_check = AllNodesAliveCondition(
            name='CheckSystems',
            required_nodes=['time_provider', 'patrol_engine'])
        time_branch = py_trees.composites.Selector(
            name='TimeBasedRoute', memory=False)
        day_seq = py_trees.composites.Sequence(name='DayRoute', memory=True)
        day_seq.add_children([
            IsDaytimeCondition(name='IsDaytime'),
            ExecutePatrolAction(
                name='DayPatrol', route_id='day_route',
                duration=route_duration, patrol_points=points_dict),
        ])
        night_seq = py_trees.composites.Sequence(name='NightRoute', memory=True)
        night_seq.add_children([
            ExecutePatrolAction(
                name='NightPatrol', route_id='night_route',
                duration=route_duration, patrol_points=points_dict),
        ])
        time_branch.add_children([day_seq, night_seq])
        root.add_children([slot_check, nodes_check, time_branch])
        return py_trees.trees.BehaviourTree(root)

    def _time_cb(self, msg):
        py_trees.blackboard.Blackboard.set('latest_time', msg)

    def _status_cb(self, msg):
        py_trees.blackboard.Blackboard.set('latest_status', msg)

    def _tick_tree(self):
        self.tree.tick()

    def _get_checklist_cb(self, request, response):
        response.checklist = self._build_checklist_msg()
        return response

    def _build_checklist_msg(self):
        """构造 PatrolChecklist 消息（含实际进度）。"""
        msg = PatrolChecklist()
        msg.points = self._checklist
        try:
            elapsed = py_trees.blackboard.Blackboard.get('patrol_elapsed')
            remaining = py_trees.blackboard.Blackboard.get('patrol_remaining')
            running = py_trees.blackboard.Blackboard.get('patrol_running')
            current_idx = py_trees.blackboard.Blackboard.get(
                'patrol_current_point')
        except KeyError:
            elapsed = 0.0
            remaining = 0.0
            running = False
            current_idx = -1
        msg.elapsed_sec = float(elapsed)
        msg.remaining_sec = float(remaining)
        msg.current_index = int(current_idx)
        return msg

    def _publish_checklist(self):
        msg = self._build_checklist_msg()
        self._checklist_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = PatrolTreeEngine()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()


if __name__ == '__main__':
    main()
