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

"""Tests for the Library Usage page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.library_rst import render_library_page
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

LIBRARY = {
    'cmake': {
        'find_package': ['demo'], 'config': 'demo',
        'targets': [
            {'name': 'demo::demo', 'type': 'SHARED', 'library': 'lib/libdemo.so', 'main': True},
            {'name': 'demo::demo_node', 'type': 'SHARED', 'loaded_at_run_time': True},
        ]},
    'headers': {'include_dirs': ['include/demo'], 'count': 3,
                'files': ['demo/buffer.hpp', 'demo/demo.hpp', 'demo/detail/impl.hpp']},
    'python': {'modules': ['demo']},
    'pkg_config': ['demo'],
}


def make_scan(library=None):
    """Return a PackageScan with a library block."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       library=dict(library or {}))


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No page without a library block, or with one that has nothing usable."""
    assert render_library_page(make_scan()) is None
    assert render_library_page(make_scan({'cmake': {}, 'python': {'modules': []}})) is None


def test_page():
    """The page shows the package.xml line, CMake, headers and Python."""
    page = render_library_page(make_scan(LIBRARY), cpp_api='generated/index')
    parse(page)
    assert '<depend>demo</depend>' in page
    assert 'find_package(demo REQUIRED)' in page
    # The main target is linked; the component library is listed, marked.
    assert 'target_link_libraries(my_target PUBLIC demo::demo)' in page
    assert '* ``demo::demo_node`` (shared\\, a plugin or component library\\, loaded at ' \
        'run time)' in page
    assert '#include "demo/demo.hpp"' in page
    assert '* ``demo/detail/impl.hpp``' in page
    assert ':doc:`C++ API <generated/index>`' in page
    assert 'import demo' in page
    assert 'pkg-config finds it as ``demo``' in page


def test_ament_target_dependencies():
    """A package that exports libraries but no targets uses ament_target_dependencies."""
    page = render_library_page(make_scan({'cmake': {'find_package': ['demo'],
                                                    'ament_target_dependencies': True}}))
    parse(page)
    assert 'ament_target_dependencies(my_target demo)' in page
    assert 'target_link_libraries' not in page


def test_other_config_name():
    """A plain CMake project is found by its own config name."""
    page = render_library_page(make_scan({'cmake': {
        'find_package': ['Demo', 'DemoTools'], 'config': 'Demo',
        'targets': [{'name': 'Demo::core', 'type': 'STATIC', 'main': True},
                    {'name': 'Demo::io', 'type': 'STATIC', 'main': True},
                    {'name': 'Demo::test', 'type': 'STATIC'}]}}))
    parse(page)
    assert 'find_package(Demo REQUIRED)' in page
    assert 'target_link_libraries(my_target PUBLIC Demo::core Demo::io)' in page
    assert 'also installs the CMake package configurations ``DemoTools``' in page
    assert '* ``Demo::test`` (static)' in page


def test_unclear_config():
    """Without a clear config or main target, the configs and targets are only listed."""
    page = render_library_page(make_scan({'cmake': {
        'find_package': ['A', 'B'], 'targets': [{'name': 'A::x', 'type': 'SHARED'}]}}))
    parse(page)
    assert 'find_package' not in page
    assert 'It installs the CMake package configurations ``A``, ``B``.' in page
    assert '* ``A::x`` (shared)' in page


def test_python_only():
    """A Python library only needs an exec_depend."""
    page = render_library_page(make_scan({'python': {'modules': ['demo', 'demo_utils']}}))
    parse(page)
    assert '<exec_depend>demo</exec_depend>' in page
    assert 'import demo\n   import demo_utils' in page
    assert 'CMake' not in page


def test_unsafe_names_dropped():
    """Names that could break out of a code block are left out."""
    page = render_library_page(make_scan({'python': {'modules': ['ok', 'bad\n.. raw::']}}))
    assert 'import ok' in page
    assert 'raw' not in page


def test_many_headers():
    """Long header lists show only the top-level headers."""
    files = ['demo/a.hpp'] + [f'demo/sub/h{i}.hpp' for i in range(80)]
    page = render_library_page(make_scan({'headers': {'count': 81, 'files': files}}))
    parse(page)
    assert '* ``demo/a.hpp``' in page
    assert 'demo/sub/h1.hpp' not in page
    assert '80 more in subfolders' in page


def test_parse_library():
    """The scan file's library block is read."""
    data = {'format_version': 1, 'package': 'demo', 'library': LIBRARY}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo')
    assert warnings == []
    assert scan.library == LIBRARY
    scan, warnings = parse_package_scan(dict(data, library=['x']), '/p', 'demo')
    assert warnings == ["expected 'library' to be a mapping"]
