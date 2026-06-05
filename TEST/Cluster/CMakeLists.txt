include(FetchContent)

# 自动下载 Google Test v1.14.0
FetchContent_Declare(
    googletest
    GIT_REPOSITORY https://github.com/google/googletest.git
    GIT_TAG        v1.14.0
)
# 防止 GTest 覆盖编译器选项（Windows MSVC 运行时）
set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(googletest)

include(GoogleTest)

# PCD 测试数据路径
set(TEST_PCD_DIR "${PROJECT_SOURCE_DIR}/点云生成/matplot/linear_outpos")

# ---------- test_kdtree ----------
add_executable(test_kdtree test_kdtree.cpp)
target_link_libraries(test_kdtree PRIVATE gtest_main cluster_lib)
target_compile_definitions(test_kdtree PRIVATE TEST_DATA_DIR="${TEST_PCD_DIR}")
gtest_discover_tests(test_kdtree)

# ---------- test_dbscan ----------
add_executable(test_dbscan test_dbscan.cpp)
target_link_libraries(test_dbscan PRIVATE gtest_main cluster_lib)
target_compile_definitions(test_dbscan PRIVATE TEST_DATA_DIR="${TEST_PCD_DIR}")
gtest_discover_tests(test_dbscan)

# ---------- test_pcd_reader ----------
add_executable(test_pcd_reader test_pcd_reader.cpp)
target_link_libraries(test_pcd_reader PRIVATE gtest_main cluster_lib)
target_compile_definitions(test_pcd_reader PRIVATE TEST_DATA_DIR="${TEST_PCD_DIR}")
gtest_discover_tests(test_pcd_reader)
