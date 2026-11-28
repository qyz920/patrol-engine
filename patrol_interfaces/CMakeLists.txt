cmake_minimum_required(VERSION 3.8)
project(patrol_interfaces)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
endif()

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/TimeOfDay.msg"
  "msg/NodeStatusItem.msg"
  "msg/StatusList.msg"
  "msg/PatrolPoint.msg"
  "msg/PatrolChecklist.msg"
  "srv/QueryTime.srv"
  "srv/SyncNTP.srv"
  "srv/GetPatrolChecklist.srv"
  "action/PatrolMission.action"
)

ament_package()
