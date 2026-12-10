"""EKF 对照实验：imu_node + robot_localization ekf_node + compare_node + RViz2。

两种配置用来复现论文里的核心结论：

    ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_raw.yaml
        只融合陀螺/加计，没有任何绝对航向观测 → 偏航必然缓慢漂移（重力轴不可观测）

    ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_mag.yaml
        额外融合磁力计给出的偏航 → 偏航被锚定，RMSE 明显下降

退出时 compare_node 会把两条曲线写成 CSV，可直接画进报告。
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description() -> LaunchDescription:
    pkg_share = get_package_share_directory("mpu6050_imu")
    config_dir = os.path.join(pkg_share, "config")

    args = [
        DeclareLaunchArgument("source", default_value="synthetic"),
        DeclareLaunchArgument("port", default_value="/dev/ttyUSB0"),
        DeclareLaunchArgument("replay_path", default_value=""),
        DeclareLaunchArgument("speed", default_value="1.0"),
        DeclareLaunchArgument("rate", default_value="100.0"),
        DeclareLaunchArgument("ekf_config", default_value="ekf_raw.yaml"),
        DeclareLaunchArgument("csv_path", default_value="yaw_compare.csv"),
        DeclareLaunchArgument("rviz", default_value="true"),
    ]

    imu_node = Node(
        package="mpu6050_imu",
        executable="imu_node",
        name="mpu6050_imu_node",
        output="screen",
        parameters=[{
            "source": LaunchConfiguration("source"),
            "port": LaunchConfiguration("port"),
            "replay_path": LaunchConfiguration("replay_path"),
            "speed": ParameterValue(LaunchConfiguration("speed"), value_type=float),
            "rate": ParameterValue(LaunchConfiguration("rate"), value_type=float),
            "frame_id": "imu_link",
        }],
    )

    ekf_node = Node(
        package="robot_localization",
        executable="ekf_node",
        name="ekf_filter_node",
        output="screen",
        parameters=[PathJoinSubstitution([config_dir, LaunchConfiguration("ekf_config")])],
        remappings=[("odometry/filtered", "odometry/filtered")],
    )

    compare_node = Node(
        package="mpu6050_imu",
        executable="compare_node",
        name="yaw_compare_node",
        output="screen",
        parameters=[{"csv_path": LaunchConfiguration("csv_path")}],
    )

    static_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="imu_link_static_tf",
        arguments=[
            "--x", "0", "--y", "0", "--z", "0",
            "--qx", "0", "--qy", "0", "--qz", "0", "--qw", "1",
            "--frame-id", "base_link", "--child-frame-id", "imu_link",
        ],
    )

    rviz = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        arguments=["-d", os.path.join(config_dir, "imu_ekf.rviz")],
        condition=IfCondition(LaunchConfiguration("rviz")),
        output="log",
    )

    return LaunchDescription(args + [imu_node, static_tf, ekf_node, compare_node, rviz])
