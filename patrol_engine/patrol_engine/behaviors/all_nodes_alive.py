"""条件节点：检查关键节点是否全部在线。"""

import py_trees


class AllNodesAliveCondition(py_trees.behaviour.Behaviour):
    def __init__(self, name='AllNodesAlive', required_nodes=None):
        super().__init__(name)
        self.required_nodes = required_nodes or []
        self.blackboard = self.attach_blackboard_client(name=name)
        self.blackboard.register_key(
            key='latest_status', access=py_trees.common.Access.READ)

    def update(self):
        try:
            status_msg = self.blackboard.latest_status
        except KeyError:
            return py_trees.common.Status.FAILURE
        if status_msg is None:
            return py_trees.common.Status.FAILURE
        alive_set = {n.node_name for n in status_msg.nodes if n.is_alive}
        for req in self.required_nodes:
            if req not in alive_set:
                return py_trees.common.Status.FAILURE
        return py_trees.common.Status.SUCCESS
