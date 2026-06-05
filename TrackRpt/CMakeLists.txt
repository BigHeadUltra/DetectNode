# TrackRpt 静态库
add_library(track_rpt_lib STATIC
    ReportManager.cpp
)
target_include_directories(track_rpt_lib PUBLIC
    ${PROJECT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}
)

# 单元测试子目录
add_subdirectory(../TEST/TrackRpt ${CMAKE_CURRENT_BINARY_DIR}/TEST/TrackRpt)
