# patrol-engine

Behavior-tree-driven patrol scheduling for a ROS 2 service robot.

The robot in an exhibition hall must patrol only inside configured time windows, only when the
required subsystems are alive, and along a different route by day and by night. This repository
implements that decision logic as a `py_trees` behavior tree on ROS 2 Humble, together with the
supporting nodes it depends on: a clock provider, an NTP sync node, a node-liveness monitor, and
the custom interfaces shared between them.

## Overview

| Concern | Approach |
| --- | --- |
| When to patrol | Wall-clock time window gate (default `08:00–08:30`, `14:00–14:30`) |
| Whether it is safe to start | Liveness gate over the critical nodes (`time_provider`, `patrol_engine`) |
| Which route to take | Daytime check selects the day route; otherwise the night route is used |
| How to execute it | Action client drives the navigation stack point by point |
| How to observe it | Checklist service + 2 Hz progress topic (elapsed / remaining / current index) |

The tree is ticked at 2 Hz. Every condition is a separate, independently testable leaf, so adding a
new gate (battery level, localization confidence, ...) does not require touching the execution code.

## Behavior tree

```
PatrolSequence (Sequence, with memory)
├── CheckPatrolSlot        IsInPatrolSlotCondition  ["08:00-08:30", "14:00-14:30"]
├── CheckSystems           AllNodesAliveCondition   ["time_provider", "patrol_engine"]
└── TimeBasedRoute (Selector, without memory)
    ├── DayRoute   (Sequence): IsDaytime → DayPatrol   (route day_route)
    └── NightRoute (Sequence): NightPatrol             (route night_route, fallback)
```

* The two gates are evaluated first: outside a patrol window or with a dead critical node, the
  sequence fails immediately and nothing moves.
* `IsDaytime` reads the NTP-corrected time from the blackboard. When the daytime check fails, the
  selector falls through to the night route, so the night branch acts as the default.
* `config/patrol_tree.xml` documents the same structure in XML form (it also sketches a safe-route
  fallback branch; the running implementation uses the day/night selector above).

## Packages

| Package | Build type | Role |
| --- | --- | --- |
| `patrol_engine` | ament_python | Tree engine, behavior nodes, checklist config, launch file |
| `patrol_interfaces` | ament_cmake | Message / service / action definitions |
| `time_provider` | ament_python | Publishes NTP-corrected `TimeOfDay` (1 Hz) and answers time queries |
| `ntp_sync` | ament_python | Measures the NTP offset over UDP 123 and corrects the system clock |
| `status_monitor` | ament_python | Combines heartbeat timeouts and lifecycle `get_state` into `StatusList` (2 Hz) |

### Nodes in detail

**`patrol_engine`** loads `config/checklist.yaml`, builds the tree with the checklist points
inlined into the route actions, subscribes to `/time_provider/current_time` and
`/status_monitor/status_list` (both written into the py_trees blackboard), and exposes
`~/get_checklist` plus a `~/checklist` progress topic.

**`time_provider`** publishes the current wall-clock time at 1 Hz with `is_daytime`, `offset_sec`
and `time_source` fields. It refreshes the offset from `/ntp_sync/sync_ntp` every 60 s and applies
it when publishing, so consumers get a corrected time even when the node is not allowed to touch
the system clock.

**`ntp_sync`** is a thin wrapper around `ntplib`: it measures the offset against
`ntp.aliyun.com` (configurable parameter) and, if privileged, sets the system clock with
`date -s`. It measures automatically every 10 min and every time `/ntp_sync/sync_ntp` is called,
returning the measured offset in the response.

**`status_monitor`** treats two kinds of nodes differently: regular nodes (`time_provider`,
`patrol_engine`, `ntp_sync`) are judged alive by a 5 s heartbeat timeout on `/<node>/heartbeat`;
managed lifecycle nodes are queried through `/get_state`. The result is published as `StatusList`,
which is what the tree's `AllNodesAliveCondition` consumes.

## ROS 2 interfaces

Topics:

| Topic | Type | Publisher | Rate |
| --- | --- | --- | --- |
| `/time_provider/current_time` | `patrol_interfaces/TimeOfDay` | time_provider | 1 Hz |
| `/status_monitor/status_list` | `patrol_interfaces/StatusList` | status_monitor | 2 Hz |
| `/patrol_engine/checklist` | `patrol_interfaces/PatrolChecklist` | patrol_engine | 2 Hz |
| `/<node_name>/heartbeat` | `std_msgs/Empty` | time_provider, patrol_engine, ntp_sync | 1 Hz |

Services:

| Service | Type | Provider | Purpose |
| --- | --- | --- | --- |
| `/ntp_sync/sync_ntp` | `patrol_interfaces/SyncNTP` | ntp_sync | Measure offset (and correct clock) |
| `/time_provider/query_time` | `patrol_interfaces/QueryTime` | time_provider | Query corrected time |
| `/patrol_engine/get_checklist` | `patrol_interfaces/GetPatrolChecklist` | patrol_engine | Checklist + live progress |

Actions (client side, provided by the navigation stack):

| Action | Type | Purpose |
| --- | --- | --- |
| `/slam_controller/navigate_to_poi` | `NavigateToPoi` | Navigate to one checklist point |
| `/slam_controller/go_home` | `GoHome` | Return to the dock |

`PatrolMission.action` is defined but not wired into the tree yet; the current implementation
drives the route directly from the behavior node.

## Configuration

`patrol_engine/config/checklist.yaml` defines the points:

```yaml
checklist:
  - id: "POINT_01"
    name: "entrance"      # must match a POI name registered on the robot base
    x: 0.0
    y: 0.0
    action_type: "inspect"     # inspect | take_photo | park
```

Patrol windows are currently hardcoded in `_build_tree()` of `patrol_engine/tree_engine.py`.
The per-point timeout (120 s), speed ratio (50%) and the estimated duration used for progress
reporting (`max(30 s, 60 s × points)`) are set in the same place and in `execute_patrol.py`.

## Build and run

```bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone https://github.com/qyz920/patrol-engine.git
cd ~/ros2_ws
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
source install/setup.bash
ros2 launch patrol_engine patrol.launch.py
```

Python dependencies: `py_trees`, `pyyaml`, `ntplib`
(`pip install py_trees pyyaml ntplib`).

To force a patrol regardless of the time window while debugging, temporarily change the slot list
in `_build_tree()`, or publish a time message inside a window:

```bash
ros2 topic echo /time_provider/current_time
ros2 service call /patrol_engine/get_checklist patrol_interfaces/srv/GetPatrolChecklist "{}"
```

## Platform dependencies

These packages come from the target robot and are **not** part of this repository:

| Component | Interface | Used for |
| --- | --- | --- |
| `slam_controller` | Action `NavigateToPoi`, `GoHome` | Navigation and docking |
| `speechnode` | Topic `/speechnode/input` (JSON) | Speech announcements |
| `upper_body_controller_interfaces` | Service `StartAction` | Head/arm look-around during inspection (stub) |

Without them the tree still ticks — the conditions evaluate normally — but navigation, speech and
physical actions have no effect. Replace the interface names in `execute_patrol.py` to run against
a different stack.

## Design notes

* **Wall-clock gating instead of ROS time.** Patrol windows are a human concept; gating on a
  ROS clock that is not anchored to wall time produces patrols at the wrong hour. The clock
  provider applies the NTP offset to the value it publishes, which keeps the scheduler correct
  without giving the engine root privileges.
* **Failure of one point does not abort the mission.** Rejected or failed navigation goals are
  logged and skipped, the next point is attempted, and progress keeps updating. For a patrol robot
  a partial route is more useful than a stalled one.
* **Conditions are separate leaves.** Time-window, liveness and day/night checks are independent
  of the route execution node, which keeps each one testable by injecting blackboard values.

## Known limitations

* Patrol windows are hardcoded; they should be a parameter or part of the YAML config.
* The night branch has no explicit nighttime condition — it is the fallback when `IsDaytime`
  fails, so the tree cannot express "no patrol by night".
* `duration` only feeds the progress estimate (`elapsed_sec` / `remaining_sec`); reaching it does
  not cancel the mission.
* `inspect` and `take_photo` are stubs: they announce over speech but do not drive sensors or the
  camera yet.
* Day and night routes share the same checklist; `visited` flags are not persisted across runs.
* `ntp_sync` calls `date -s`, which needs root and can conflict with `systemd-timesyncd`; in a
  deployment without privileges only the offset returned by the service is usable.
* No unit tests and no simulation — validation was done on the target robot by inspecting topics,
  services and the tree's log output.

## License

Apache-2.0. Third-party dependencies: `rclpy` (Apache-2.0), `py_trees` (BSD-3-Clause),
`ntplib` (MIT).
