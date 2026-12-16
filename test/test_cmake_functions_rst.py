# Copyright 2026 Open Source Robotics Foundation, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for the CMake Functions page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.cmake_functions_rst import render_cmake_functions_page, usage
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

REGISTER = {
    'name': 'demo_register_node', 'kind': 'macro',
    'file': 'share/demo/cmake/demo_register_node.cmake', 'find_package': 'demo',
    'params': ['target'], 'options': ['NO_CHECK'], 'one_value': ['PLUGIN'],
    'multi_value': ['SOURCES'],
    'description': 'Register a node.\n\nIt does things.\n\n'
                   ':param target: the target\n  to register\n:type target: string\n'
                   ':param PLUGIN: the class',
}
FUNCTIONS = [
    REGISTER,
    {'name': 'demo_helper', 'file': 'share/demo/cmake/other.cmake', 'find_package': None},
    {'name': '_demo_internal', 'internal': True, 'find_package': 'demo'},
]


def make_scan(functions=()):
    """Return a PackageScan with CMake functions."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       cmake_functions=tuple(functions))


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No page without functions."""
    assert render_cmake_functions_page(make_scan()) is None


def test_usage():
    """Usage lines show positional parameters and keywords; long ones are wrapped."""
    assert usage(REGISTER) == \
        'demo_register_node(<target> [NO_CHECK] [PLUGIN <value>] [SOURCES <values>...])'
    assert usage({'name': 'f', 'options': '?'}) == 'f(...)'
    long = dict(REGISTER, one_value=[f'KEYWORD_{i}' for i in range(8)])
    assert usage(long).startswith('demo_register_node(\n  <target>\n')


def test_page():
    """Functions by find_package, then others, then internal ones by name."""
    page = render_cmake_functions_page(make_scan(FUNCTIONS))
    parse(page)
    assert 'From find\\_package\\(demo\\)' in page
    assert '.. code-block:: cmake\n\n   find_package(demo REQUIRED)' in page
    assert 'Macro, defined in ``share/demo/cmake/demo_register_node.cmake``.' in page
    assert 'Register a node\\.\n\nIt does things\\.' in page
    # ament-style fields become a parameter list, continuation lines joined.
    assert '* ``target`` (string): the target to register' in page
    assert '* ``PLUGIN``: the class' in page
    assert page.index('From find') < page.index('Other Functions') < \
        page.index('Internal Functions')
    assert '``_demo_internal``' in page
    assert '\n_demo_internal\n~~~' not in page


def test_parse_cmake_functions():
    """The scan file's cmake_functions list is read."""
    data = {'format_version': 1, 'package': 'demo', 'cmake_functions': FUNCTIONS + [3]}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo')
    assert warnings == []
    assert list(scan.cmake_functions) == FUNCTIONS
    scan, warnings = parse_package_scan(dict(data, cmake_functions={'a': 1}), '/p', 'demo')
    assert warnings == ["expected 'cmake_functions' to be a list"]
