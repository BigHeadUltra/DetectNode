# Cluster 静态库
add_library(cluster_lib STATIC
    DBSCAN.cpp
    PCDReader.cpp
)
target_include_directories(cluster_lib PUBLIC
    ${PROJECT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}
)

# Windows 下 MSVC 需要 filesystem 不需要额外链接
# GCC/Clang 下可能需要 -lstdc++fs
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_VERSION VERSION_LESS "9.1")
    target_link_libraries(cluster_lib PUBLIC stdc++fs)
endif()

# 聚类主程序
add_executable(cluster_app ClusterApp.cpp)
target_link_libraries(cluster_app PRIVATE cluster_lib)

# Plot 导出工具（可选，需要 plot/PlotExporter.cpp）
# add_executable(plot_exporter plot/PlotExporter.cpp)
# target_link_libraries(plot_exporter PRIVATE cluster_lib)

# 单元测试子目录
add_subdirectory(../TEST/Cluster ${CMAKE_CURRENT_BINARY_DIR}/TEST/Cluster)
