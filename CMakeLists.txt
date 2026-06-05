cmake_minimum_required(VERSION 3.14)
project(DetectNode LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Windows MSVC UTF-8 源码编码支持
if(MSVC)
    add_compile_options(/utf-8)
endif()

enable_testing()

add_subdirectory(Cluster)
add_subdirectory(TrackLifeMng)
add_subdirectory(TrackRpt)
add_subdirectory(bindings)
