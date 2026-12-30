cmake_minimum_required(VERSION 3.18)
project(recsys_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# pybind11 is installed in the project virtualenv. Pass its CMake dir with:
#   -Dpybind11_DIR=$(../.venv/bin/python -m pybind11 --cmakedir)
set(PYBIND11_FINDPYTHON ON)
find_package(pybind11 CONFIG REQUIRED)

# Pure C++ core (no Python dependency), so it can be tested on its own later.
add_library(recsys_lib STATIC src/recommender.cpp src/learner.cpp)
set_target_properties(recsys_lib PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(recsys_lib PUBLIC include)

# The Python extension module that Django imports.
pybind11_add_module(recsys_core src/bindings.cpp)
target_link_libraries(recsys_core PRIVATE recsys_lib)

# Put the built module next to the Django app that imports it.
set_target_properties(recsys_core PROPERTIES
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/../backend/recommendations"
)
