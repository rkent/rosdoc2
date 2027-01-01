cmake_minimum_required(VERSION 3.20)
project(cmake_alt_python)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

set(MODULE_NAME alt_name)
ament_python_install_package(${MODULE_NAME} PACKAGE_DIR python/${MODULE_NAME})

ament_package()
