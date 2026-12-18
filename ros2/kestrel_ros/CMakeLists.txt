cmake_minimum_required(VERSION 3.20)
project(kestrel_ros LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(sensor_msgs REQUIRED)
find_package(nav_msgs REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(std_msgs REQUIRED)
find_package(px4_msgs QUIET)  # the PX4 bridge is built only when px4_msgs is in the workspace

# The Kestrel core library from the repository root (two levels up).
set(KESTREL_BUILD_TESTS OFF CACHE BOOL "" FORCE)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../.. kestrel_core EXCLUDE_FROM_ALL)
set_target_properties(kestrel PROPERTIES POSITION_INDEPENDENT_CODE ON)

foreach(node sim nav mission)
  add_executable(${node}_node src/${node}_node.cpp)
  target_link_libraries(${node}_node kestrel)
  ament_target_dependencies(${node}_node rclcpp sensor_msgs nav_msgs geometry_msgs std_msgs)
  install(TARGETS ${node}_node DESTINATION lib/${PROJECT_NAME})
endforeach()

if(px4_msgs_FOUND)
  add_executable(px4_bridge_node src/px4_bridge_node.cpp)
  target_link_libraries(px4_bridge_node kestrel)
  ament_target_dependencies(px4_bridge_node rclcpp px4_msgs)
  install(TARGETS px4_bridge_node DESTINATION lib/${PROJECT_NAME})
else()
  message(STATUS "px4_msgs not found: skipping px4_bridge_node")
endif()

install(DIRECTORY launch DESTINATION share/${PROJECT_NAME})
install(FILES ${CMAKE_CURRENT_SOURCE_DIR}/../../scenarios/nominal.cfg DESTINATION share/${PROJECT_NAME}/scenarios)

if(BUILD_TESTING)
  find_package(launch_testing_ament_cmake REQUIRED)
  add_launch_test(test/test_sil.py TIMEOUT 300)
  add_executable(test_odometry test/test_odometry.cpp)
  target_link_libraries(test_odometry kestrel)
  ament_target_dependencies(test_odometry nav_msgs)
  add_test(NAME odometry COMMAND test_odometry)
endif()

ament_package()
