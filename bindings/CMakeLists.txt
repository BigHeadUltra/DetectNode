# bindings/CMakeLists.txt
# 管理所有 pybind11 Python 绑定模块

# 查找 pybind11（可选依赖）
find_package(pybind11 QUIET)

if(pybind11_FOUND)
    message(STATUS "pybind11 found - building Python binding modules")
    
    # ===== Cluster binding =====
    # 将 DBSCAN 聚类算法暴露给 Python
    pybind11_add_module(cluster_binding Cluster/dbscan_binding.cpp)
    target_include_directories(cluster_binding PRIVATE 
        ${PROJECT_SOURCE_DIR}/Cluster
        ${PROJECT_SOURCE_DIR}
    )
    target_link_libraries(cluster_binding PRIVATE cluster_lib)
    message(STATUS "  - cluster_binding module configured")
    
    # ===== TrackLifeMng binding =====
    # 将航迹管理和上报功能暴露给 Python
    pybind11_add_module(track_binding TrackLifeMng/track_binding.cpp)
    target_include_directories(track_binding PRIVATE 
        ${PROJECT_SOURCE_DIR}/TrackLifeMng
        ${PROJECT_SOURCE_DIR}/TrackRpt
        ${PROJECT_SOURCE_DIR}
    )
    target_link_libraries(track_binding PRIVATE 
        tracklifemng_lib 
        track_rpt_lib
    )
    message(STATUS "  - track_binding module configured")
    
else()
    message(STATUS "pybind11 not found - skipping all Python binding modules")
    message(STATUS "  Install pybind11 to enable Python bindings:")
    message(STATUS "    pip install pybind11")
    message(STATUS "    or: vcpkg install pybind11")
endif()
