cmake_minimum_required(VERSION 3.8)
project(mpu6050_imu_cpp)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 17)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
endif()

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(sensor_msgs REQUIRED)

# ---------------- 解析器：纯标准库，不依赖 ROS ----------------
add_library(frame_parser src/frame_parser.cpp)
target_include_directories(frame_parser PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>)
target_compile_features(frame_parser PUBLIC cxx_std_17)

# ---------------- ROS2 节点 ----------------
add_executable(imu_node_cpp src/imu_node.cpp)
target_link_libraries(imu_node_cpp frame_parser)
ament_target_dependencies(imu_node_cpp rclcpp sensor_msgs)

# ---------------- 离线解析 CLI（不需要 ROS2 也能单独编译） ----------------
add_executable(frame_dump tools/frame_dump.cpp)
target_link_libraries(frame_dump frame_parser)

install(TARGETS imu_node_cpp frame_dump
  DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY include/
  DESTINATION include)

# ---------------- 测试 ----------------
if(BUILD_TESTING)
  add_executable(test_frame_parser test/test_frame_parser.cpp)
  target_link_libraries(test_frame_parser frame_parser)
  add_test(NAME frame_parser COMMAND test_frame_parser)
endif()

ament_package()
