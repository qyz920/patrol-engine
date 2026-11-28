"""条件节点：判断当前时间是否在巡逻时段内。

参数化时段列表（"08:00-08:30,14:00-14:30"），从黑板读取 latest_time。
"""

import py_trees


class IsInPatrolSlotCondition(py_trees.behaviour.Behaviour):
    def __init__(self, name='IsInPatrolSlot', slots=None):
        super().__init__(name)
        # slots 形如 [("08:00", "08:30"), ("14:00", "14:30")]
        self.slots = slots or []
        self.blackboard = self.attach_blackboard_client(name=name)
        self.blackboard.register_key(
            key='latest_time', access=py_trees.common.Access.READ)

    def _in_slot(self, hour, minute):
        cur = hour * 60 + minute
        for start_str, end_str in self.slots:
            sh, sm = [int(x) for x in start_str.split(':')]
            eh, em = [int(x) for x in end_str.split(':')]
            if sh * 60 + sm <= cur <= eh * 60 + em:
                return True
        return False

    def update(self):
        try:
            time_msg = self.blackboard.latest_time
        except KeyError:
            return py_trees.common.Status.FAILURE
        if time_msg is None:
            return py_trees.common.Status.FAILURE
        if self._in_slot(time_msg.hour, time_msg.minute):
            return py_trees.common.Status.SUCCESS
        return py_trees.common.Status.FAILURE
