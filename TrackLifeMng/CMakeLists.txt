# TrackLifeMng 静态库
add_library(tracklifemng_lib STATIC
    Track.cpp
    TrackManager.cpp
)
target_include_directories(tracklifemng_lib PUBLIC
    ${PROJECT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}
)

# 单元测试子目录
add_subdirectory(../TEST/TrackLifeMng ${CMAKE_CURRENT_BINARY_DIR}/TEST/TrackLifeMng)
