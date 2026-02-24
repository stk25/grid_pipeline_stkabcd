# Tests using Google Test

include(FetchContent)
FetchContent_Declare(
    googletest
    GIT_REPOSITORY https://github.com/google/googletest.git
    GIT_TAG v1.14.0
)
FetchContent_MakeAvailable(googletest)

# Test executable
add_executable(grid_pipeline_tests
    test_node.cpp
    test_edge.cpp
    test_workflow.cpp
    test_executor.cpp
    test_middleware.cpp
)

target_link_libraries(grid_pipeline_tests 
    grid_pipeline
    gtest
    gtest_main
)

include(GoogleTest)
gtest_discover_tests(grid_pipeline_tests)
