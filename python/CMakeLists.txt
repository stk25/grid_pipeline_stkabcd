# Python bindings using pybind11

# Find Python
find_package(Python3 REQUIRED COMPONENTS Interpreter Development)

# Try to find pybind11 via CMake config first (pip installed), then fall back to submodule
find_package(pybind11 CONFIG QUIET)
if(NOT pybind11_FOUND)
    # Fall back to submodule
    if(EXISTS "${CMAKE_SOURCE_DIR}/third_party/pybind11/CMakeLists.txt")
        add_subdirectory(${CMAKE_SOURCE_DIR}/third_party/pybind11 pybind11)
    else()
        message(FATAL_ERROR "pybind11 not found. Either install via pip (pip install pybind11) or initialize the git submodule (git submodule update --init)")
    endif()
endif()

# Create the Python module
pybind11_add_module(_grid_pipeline bindings.cpp)

# Link with the main library
target_link_libraries(_grid_pipeline PRIVATE grid_pipeline)

# Set output directory - respect CMAKE_LIBRARY_OUTPUT_DIRECTORY if set (for pip install)
# otherwise output to the source directory (for cmake build)
if(DEFINED CMAKE_LIBRARY_OUTPUT_DIRECTORY)
    set_target_properties(_grid_pipeline PROPERTIES
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_LIBRARY_OUTPUT_DIRECTORY}"
    )
else()
    set_target_properties(_grid_pipeline PROPERTIES
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/grid_pipeline"
    )
endif()

# Copy __init__.py to build directory for testing
add_custom_command(TARGET _grid_pipeline POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/grid_pipeline/__init__.py"
        "${CMAKE_BINARY_DIR}/python/grid_pipeline/__init__.py"
)

# Installation
install(TARGETS _grid_pipeline
    LIBRARY DESTINATION ${Python3_SITEARCH}/grid_pipeline
)

install(FILES grid_pipeline/__init__.py
    DESTINATION ${Python3_SITEARCH}/grid_pipeline
)
