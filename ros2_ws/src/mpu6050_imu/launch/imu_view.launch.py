"""把 IMU 数据可视化起来：imu_node + RViz2。

    ros2 launch mpu6050_imu imu_view.launch.py
    ros2 launch mpu6050_imu imu_view.launch.py source:=serial port:=/dev/ttyUSB0
    ros2 launch mpu6050_imu imu_view.launch.py source:=replay replay_path:=/tmp/imu.bin
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description() -> LaunchDescription:
    pkg_share = get_package_share_directory("mpu6050_imu")
    default_rviz = os.path.join(pkg_share, "config", "imu.rviz")

    args = [
        DeclareLaunchArgument("source", default_value="synthetic",
                              description="synthetic / serial / replay"),
        DeclareLaunchArgument("port", default_value="/dev/ttyUSB0"),
        DeclareLaunchArgument("baud", default_value="460800"),
        DeclareLaunchArgument("replay_path", default_value=""),
        DeclareLaunchArgument("speed", default_value="1.0"),
        DeclareLaunchArgument("rate", default_value="100.0"),
        DeclareLaunchArgument("frame_id", default_value="imu_link"),
        DeclareLaunchArgument("record_path", default_value=""),
        DeclareLaunchArgument("rviz", default_value="true"),
        DeclareLaunchArgument("rviz_config", default_value=default_rviz),
    ]

    imu_node = Node(
        package="mpu6050_imu",
        executable="imu_node",
        name="mpu6050_imu_node",
        output="screen",
        parameters=[{
            "source": LaunchConfiguration("source"),
            "port": LaunchConfiguration("port"),
            "baud": ParameterValue(LaunchConfiguration("baud"), value_type=int),
            "replay_path": LaunchConfiguration("replay_path"),
            "speed": ParameterValue(LaunchConfiguration("speed"), value_type=float),
            "rate": ParameterValue(LaunchConfiguration("rate"), value_type=float),
            "frame_id": LaunchConfiguration("frame_id"),
            "record_path": LaunchConfiguration("record_path"),
            "publish_tf": True,
            "tf_parent_frame": "odom",
        }],
    )

    rviz = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        arguments=["-d", LaunchConfiguration("rviz_config")],
        condition=IfCondition(LaunchConfiguration("rviz")),
        output="log",
    )

    return LaunchDescription(args + [imu_node, rviz])
