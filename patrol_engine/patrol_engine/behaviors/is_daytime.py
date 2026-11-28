"""条件节点：判断当前是否为白天（6:00-18:00）。"""

import py_trees


class IsDaytimeCondition(py_trees.behaviour.Behaviour):
    def __init__(self, name='IsDaytime'):
        super().__init__(name)
        self.blackboard = self.attach_blackboard_client(name=name)
        self.blackboard.register_key(
            key='latest_time', access=py_trees.common.Access.READ)

    def update(self):
        try:
            time_msg = self.blackboard.latest_time
        except KeyError:
            return py_trees.common.Status.FAILURE
        if time_msg is None:
            return py_trees.common.Status.FAILURE
        return (py_trees.common.Status.SUCCESS if time_msg.is_daytime
                else py_trees.common.Status.FAILURE)
