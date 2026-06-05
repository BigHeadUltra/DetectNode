include(FetchContent)

# 如果上层已声明 GTest，此处可直接使用
if(NOT TARGET gtest)
    FetchContent_Declare(
        googletest
        GIT_REPOSITORY https://github.com/google/googletest.git
        GIT_TAG        v1.14.0
    )
    set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(googletest)
endif()

include(GoogleTest)

# ---------- test_report_manager ----------
add_executable(test_report_manager test_report_manager.cpp)
target_link_libraries(test_report_manager PRIVATE gtest_main track_rpt_lib)
gtest_discover_tests(test_report_manager)

# ---------- test_report_core_algorithms ----------
add_executable(test_report_core_algorithms test_core_algorithms.cpp)
target_link_libraries(test_report_core_algorithms PRIVATE gtest_main track_rpt_lib)
gtest_discover_tests(test_report_core_algorithms)
