"""Build the small native DSP extension for the host Python interpreter."""
import sys

from setuptools import Extension, setup

flags = ["/std:c++17", "/O2"] if sys.platform == "win32" else ["-std=c++17", "-O3"]
setup(
    name="taverna-voice",
    version="2.0.0",
    packages=["taverna"],
    ext_modules=[Extension("taverna._stretch", ["native/stretch.cpp"], language="c++",
                           include_dirs=["native/vendor", "native/vendor/include"], extra_compile_args=flags)],
)
