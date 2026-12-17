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

"""Tests for the Vendored Library page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan
from rosdoc2.verbs.build.vendor_rst import project_name, render_vendor_page

SYSTEM = {
    'mechanism': 'ament_vendor',
    'upstream': [{'target': 'yaml_cpp_vendor', 'url': 'https://github.com/jbeder/yaml-cpp.git',
                  'vcs_type': 'git', 'version': '0.8.0',
                  'patches': ['patches/0001.patch', 'patches/0002.patch']}],
    'find_package': {'name': 'yaml-cpp', 'version': '0.8.0'},
    'bundled': False, 'bundled_files': 0, 'ubuntu': 'noble',
    'system_depends': [{'key': 'yaml-cpp', 'packages': ['libyaml-cpp-dev']},
                       {'key': 'gz-math7', 'packages': None},
                       {'key': 'cargo', 'packages': ['cargo'], 'build_only': True}],
}
BUNDLED = {
    'mechanism': 'ament_vendor',
    'upstream': [
        {'url': 'https://github.com/eclipse-zenoh/zenoh-c.git',
         'version': 'b8df2bb0bca17c14cf2a7b4813199af9f92f101a'},
        {'url': 'https://github.com/eclipse-zenoh/zenoh-cpp', 'version': '1.0.0'}],
    'find_package': {'name': 'zenohc'},
    'bundled': True, 'bundled_files': 85, 'bundled_in': ['opt/zenoh_cpp_vendor/'],
    'cmake_configs': ['zenohc', 'zenohcxx'],
}


def make_scan(vendor):
    """Return a PackageScan with a vendor block."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo_vendor',
                       release_version='1.0', vendor=vendor)


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No section without a vendor block, or with one that names nothing."""
    assert render_vendor_page(make_scan({})) is None
    assert render_vendor_page(make_scan({'mechanism': None, 'bundled': False})) is None


def test_system_copy():
    """A vendor package whose release uses the system library."""
    text = render_vendor_page(make_scan(SYSTEM))
    parse(text)
    assert text.startswith('Vendored Library\n================\n')
    assert '``demo_vendor`` vendors **yaml\\-cpp** (``0.8.0``; 2 patches: ``0001.patch``, ' \
        '``0002.patch``) from `' in text
    assert '<https://github.com/jbeder/yaml-cpp.git>`__, fetched by ``ament_vendor``.' in text
    assert 'does not include its own build of it: ``find_package(yaml-cpp 0.8.0)`` found ' \
        'the system copy when it was built, and installing it installs ``libyaml-cpp-dev``, ' \
        '``gz-math7``.' in text
    assert '.. code-block:: xml\n   :force:\n\n   <depend>demo_vendor</depend>' in text
    assert '.. code-block:: cmake\n   :force:\n\n   find_package(yaml-cpp REQUIRED)' in text
    # The upstream section lists every patch with its path.
    assert 'yaml\\-cpp\n~~~~~~~~' in text
    assert '* ``patches/0001.patch``' in text
    # Without a Library Usage page, say where the headers come from.
    assert 'Its headers and libraries come from the system packages ``libyaml-cpp-dev``' in text
    assert '* System dependencies (rosdep keys → Ubuntu noble packages): ``yaml-cpp`` → ' \
        '``libyaml-cpp-dev``, ``gz-math7`` (no rosdep rule for Ubuntu noble)' in text
    assert '* Needed only to build it (rosdep keys → Ubuntu noble packages): ``cargo``\n' \
        in text


def test_bundled():
    """A vendor package that ships its own build of several projects."""
    text = render_vendor_page(make_scan(BUNDLED), has_library_page=True)
    parse(text)
    assert 'vendors these projects, fetched by ``ament_vendor``:' in text
    assert '* **zenoh\\-c** (commit ``b8df2bb0bca1``) from' in text
    assert 'its own build of them (85 files in ``opt/zenoh_cpp_vendor/``), made because ' \
        '``find_package(zenohc)`` found no suitable system copy.' in text
    assert 'find_package(zenohc REQUIRED)' in text
    assert 'CMake packages it installs: ``zenohc``, ``zenohcxx``.' in text
    assert 'zenoh\\-c\n~~~~~~~' in text and 'zenoh\\-cpp\n~~~~~~~~~' in text
    assert 'See :doc:`library`' in text


def test_unresolved_url():
    """A URL with an unresolved CMake variable is shown as a literal, not a link."""
    text = render_vendor_page(make_scan({'upstream': [
        {'url': 'https://example.com/${ASSET}', 'version': '1.0'}]}))
    parse(text)
    assert '``https://example.com/${ASSET}``' in text


def test_project_name():
    """Project names from git, release and archive URLs."""
    assert project_name('https://github.com/jbeder/yaml-cpp.git') == 'yaml-cpp'
    assert project_name('https://github.com/microsoft/onnxruntime/releases/download/'
                        'v1/x.tgz') == 'onnxruntime'
    assert project_name('https://www.libsdl.org/release/SDL2-2.0.20.tar.gz') == 'SDL2-2.0.20'
    assert project_name('https://x.org/${A}') == ''


def test_parse_vendor():
    """The scan file's vendor mapping is read."""
    data = {'format_version': 1, 'package': 'demo_vendor', 'vendor': SYSTEM}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo_vendor')
    assert warnings == []
    assert scan.vendor == SYSTEM
    scan, warnings = parse_package_scan(dict(data, vendor=[1]), '/p', 'demo_vendor')
    assert scan.vendor == {}
    assert warnings == ["expected 'vendor' to be a mapping"]


def test_old_system_depends():
    """Older scan files list system dependencies as plain rosdep keys."""
    text = render_vendor_page(make_scan(dict(SYSTEM, system_depends=['yaml-cpp'],
                                             ubuntu=None)))
    parse(text)
    assert 'installing it installs ``yaml-cpp``.' in text
    assert '* System dependencies (rosdep keys): ``yaml-cpp``\n' in text
