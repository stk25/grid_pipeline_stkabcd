#!/usr/bin/env python3
"""
Setup script for GRID Pipeline Framework Python bindings.

This script builds the C++ extension module using CMake and installs
the grid_pipeline Python package.

Usage:
    pip install .
    pip install -e .  # For development (editable install)
"""

import os
import re
import subprocess
import sys
from pathlib import Path

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext


class CMakeExtension(Extension):
    """A setuptools Extension for CMake-based builds."""
    
    def __init__(self, name: str, sourcedir: str = "") -> None:
        super().__init__(name, sources=[])
        self.sourcedir = os.fspath(Path(sourcedir).resolve())


class CMakeBuild(build_ext):
    """Custom build_ext command that runs CMake to build the extension."""
    
    def build_extension(self, ext: CMakeExtension) -> None:
        # Get the directory where the extension will be placed
        ext_fullpath = Path.cwd() / self.get_ext_fullpath(ext.name)
        extdir = ext_fullpath.parent.resolve()
        
        # Set CMake build type based on debug flag
        cfg = "Debug" if self.debug else "Release"
        
        # CMake configuration arguments
        cmake_args = [
            f"-DCMAKE_LIBRARY_OUTPUT_DIRECTORY={extdir}",
            f"-DPYTHON_EXECUTABLE={sys.executable}",
            f"-DCMAKE_BUILD_TYPE={cfg}",
            "-DBUILD_PYTHON=ON",
            "-DBUILD_TESTS=OFF",
            "-DBUILD_EXAMPLES=OFF",
        ]
        
        # CMake build arguments
        build_args = ["--config", cfg]
        
        # Parallel build
        if "CMAKE_BUILD_PARALLEL_LEVEL" not in os.environ:
            if hasattr(self, "parallel") and self.parallel:
                build_args += [f"-j{self.parallel}"]
            else:
                build_args += ["-j4"]
        
        # Create build directory
        build_temp = Path(self.build_temp) / ext.name
        build_temp.mkdir(parents=True, exist_ok=True)
        
        # Run CMake configure
        subprocess.run(
            ["cmake", ext.sourcedir, *cmake_args],
            cwd=build_temp,
            check=True,
        )
        
        # Run CMake build
        subprocess.run(
            ["cmake", "--build", ".", "--target", "_grid_pipeline", *build_args],
            cwd=build_temp,
            check=True,
        )

        # Run CMake install to copy the built extension to the correct location
        subprocess.run(
            ["cmake", "--install", "."],
            cwd=build_temp,
            check=True,
        )


def get_version() -> str:
    """Extract version from python/grid_pipeline/__init__.py."""
    init_file = Path(__file__).parent / "python" / "grid_pipeline" / "__init__.py"
    content = init_file.read_text()
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', content)
    if match:
        return match.group(1)
    return "1.0.0"


def get_long_description() -> str:
    """Read the README file for long description."""
    readme = Path(__file__).parent / "README.md"
    if readme.exists():
        return readme.read_text(encoding="utf-8")
    return ""


setup(
    name="grid_pipeline",
    version=get_version(),
    author="GRID Pipeline Team",
    author_email="",
    description="A dataflow-based programming framework for scientific data processing",
    long_description=get_long_description(),
    long_description_content_type="text/markdown",
    url="https://github.com/yuyangJin/grid_science",
    project_urls={
        "Bug Tracker": "https://github.com/yuyangJin/grid_science/issues",
        "Documentation": "https://github.com/yuyangJin/grid_science/blob/main/docs/Python_API.md",
        "Source Code": "https://github.com/yuyangJin/grid_science",
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Science/Research",
        "Intended Audience :: Developers",
        "Operating System :: OS Independent",
        "Programming Language :: C++",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Scientific/Engineering",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    keywords="dataflow, pipeline, scientific-computing, parallel-processing",
    package_dir={"": "python"},
    packages=["grid_pipeline"],
    python_requires=">=3.8",
    ext_modules=[CMakeExtension("grid_pipeline._grid_pipeline")],
    cmdclass={"build_ext": CMakeBuild},
    zip_safe=False,
    extras_require={
        "dev": [
            "pytest>=6.0",
            "pytest-cov",
        ],
        "visualization": [
            "graphviz>=0.20",
        ],
    },
)
