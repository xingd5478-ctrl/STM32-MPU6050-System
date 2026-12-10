import os
from glob import glob

from setuptools import setup

package_name = "mpu6050_imu"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "launch"), glob("launch/*.launch.py")),
        (os.path.join("share", package_name, "config"), glob("config/*")),
        (os.path.join("share", package_name, "doc"), glob("doc/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="邢栋",
    maintainer_email="1462134726@qq.com",
    description="STM32 + MPU6050 惯性数据流的 ROS2 接口层",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "imu_node = mpu6050_imu.imu_node:main",
            "compare_node = mpu6050_imu.compare_node:main",
        ],
    },
)
