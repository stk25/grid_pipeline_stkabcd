cmake_minimum_required(VERSION 3.14)
project(grid_pipeline VERSION 1.0.0 LANGUAGES CXX)

# C++ Standard
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Options
option(BUILD_TESTS "Build unit tests" ON)
option(BUILD_EXAMPLES "Build example programs" ON)
option(BUILD_PYTHON "Build Python bindings" ON)

# Find threads
find_package(Threads REQUIRED)

# Library source files
set(GRID_PIPELINE_SOURCES
    src/node.cpp
    src/edge.cpp
    src/workflow.cpp
    src/executor.cpp
    src/checkpoint.cpp
    src/monitor.cpp
)

# Create library
add_library(grid_pipeline STATIC ${GRID_PIPELINE_SOURCES})

# Enable position-independent code for Python bindings
set_target_properties(grid_pipeline PROPERTIES POSITION_INDEPENDENT_CODE ON)

target_include_directories(grid_pipeline 
    PUBLIC 
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
        $<INSTALL_INTERFACE:include>
)

target_link_libraries(grid_pipeline PUBLIC Threads::Threads)

# Examples
if(BUILD_EXAMPLES)
    add_subdirectory(examples)
endif()

# Tests
if(BUILD_TESTS)
    enable_testing()
    add_subdirectory(tests)
endif()

# Python bindings
if(BUILD_PYTHON)
    add_subdirectory(python)
endif()

# Installation
# install(TARGETS grid_pipeline
#     EXPORT grid_pipeline-targets
#     LIBRARY DESTINATION lib
#     ARCHIVE DESTINATION lib
#     RUNTIME DESTINATION bin
#     INCLUDES DESTINATION include
# )

# install(DIRECTORY include/ DESTINATION include)
