"""综合启动文件（简化版：不含 log_recorder，仅启动核心节点）。

启动顺序：time_provider → ntp_sync → status_monitor → patrol_engine。
"""

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    time_provider = Node(
        package='time_provider',
        executable='time_provider_node',
        name='time_provider',
        output='screen',
    )

    ntp_sync = Node(
        package='ntp_sync',
        executable='ntp_sync_node',
        name='ntp_sync',
        output='screen',
        parameters=[{
            'ntp_server': 'ntp.aliyun.com',
        }],
    )

    status_monitor = Node(
        package='status_monitor',
        executable='status_monitor_node',
        name='status_monitor',
        output='screen',
    )

    patrol_engine = Node(
        package='patrol_engine',
        executable='tree_engine_node',
        name='patrol_engine',
        output='screen',
    )

    return LaunchDescription([
        time_provider,
        ntp_sync,
        status_monitor,
        patrol_engine,
    ])
