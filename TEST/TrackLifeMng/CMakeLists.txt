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

# ---------- test_id_manager ----------
add_executable(test_id_manager test_id_manager.cpp)
target_link_libraries(test_id_manager PRIVATE gtest_main tracklifemng_lib)
gtest_discover_tests(test_id_manager)

# ---------- test_track_state_machine ----------
add_executable(test_track_state_machine test_track_state_machine.cpp)
target_link_libraries(test_track_state_machine PRIVATE gtest_main tracklifemng_lib)
gtest_discover_tests(test_track_state_machine)

# ---------- test_association_logic ----------
add_executable(test_association_logic test_association_logic.cpp)
target_link_libraries(test_association_logic PRIVATE gtest_main tracklifemng_lib track_rpt_lib)
gtest_discover_tests(test_association_logic)

# ---------- test_track_core_algorithms ----------
add_executable(test_track_core_algorithms test_core_algorithms.cpp)
target_link_libraries(test_track_core_algorithms PRIVATE gtest_main tracklifemng_lib track_rpt_lib)
gtest_discover_tests(test_track_core_algorithms)
