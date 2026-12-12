cmake_minimum_required(VERSION 3.8)
project(nodl_package)

find_package(ament_cmake REQUIRED)
find_package(ament_nodl REQUIRED)

ament_nodl_register(robot_driver FILE nodl/robot_driver.nodl.yaml)
ament_nodl_register(recorder FILE nodl/tools/recorder.nodl.yaml)

ament_package()
