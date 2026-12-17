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

"""Tests for the Config Files page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.config_rst import MAX_SHOWN_LINES, render_config_page
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

PARAMS = {'path': 'config/params.yaml', 'kind': 'parameters', 'source': 'config/params.yaml',
          'nodes': [{'name': 'talker', 'parameter_count': 2, 'parameters': ['rate', 'qos.depth']},
                    {'name': '/**', 'parameter_count': 1, 'parameters': ['use_sim_time']}],
          'launch_files': ['launch/demo.launch.py', 'launch/missing.launch.py']}
RVIZ = {'path': 'rviz/demo.rviz', 'kind': 'rviz', 'source': 'rviz/demo.rviz'}
GENERATED = {'path': 'config/generated.json', 'kind': 'json', 'source': None}
NODES = {'talker.nodl.yaml': {'executables': [{'name': 'talker', 'node': '/talker'}]}}


def make_scan(config_files=(), **kwargs):
    """Return a PackageScan with config files."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       config_files=tuple(config_files), **kwargs)


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def write(folder, rel, text):
    """Write a file under folder."""
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_nothing_to_show():
    """No page without config files."""
    assert render_config_page(make_scan()) is None


def test_page(tmp_path):
    """Sections by kind, node and launch links, and short files shown."""
    write(tmp_path, 'config/params.yaml', 'talker:\n  ros__parameters:\n    rate: 2\n')
    write(tmp_path, 'rviz/demo.rviz', 'Panels: []\n')
    scan = make_scan([RVIZ, GENERATED, PARAMS], nodes=NODES, launch_files=(
        {'name': 'demo.launch.py', 'path': 'launch/demo.launch.py'},))
    page = render_config_page(scan, node_pages={'talker'}, package_dir=str(tmp_path))
    parse(page)
    # Parameter files first, then RViz, then the rest.
    assert page.index('Parameter Files') < page.index('RViz Configurations') < \
        page.index('Other Configuration Files')
    assert '``$(find-pkg-share demo)/config/params.yaml``' in page
    assert ':doc:`/talker </node_interfaces/talker>`: 2 parameters' in page
    assert '* any node that loads it: 1 parameter' in page
    assert ':doc:`launch/demo.launch.py </launch_files/launch/demo_launch_py>`' in page
    assert '``launch/missing.launch.py``' in page
    # The parameter file is shown, so its parameter names are not listed.
    assert '.. code-block:: yaml\n   :force:\n\n   talker:\n     ros__parameters:' in page
    assert '``qos.depth``' not in page
    # RViz layouts are not shown.
    assert 'Panels' not in page
    assert 'may be generated at build time' in page


def test_parameters_listed_without_source():
    """Without the file, the parameter names are listed."""
    page = render_config_page(make_scan([PARAMS]))
    parse(page)
    assert '``talker``: 2 parameters (``rate``, ``qos.depth``)' in page


def test_long_file_not_shown(tmp_path):
    """A file longer than the limit is not shown."""
    write(tmp_path, 'config/params.yaml',
          'talker:\n  ros__parameters:\n' + ''.join(
              f'    p{i}: {i}\n' for i in range(MAX_SHOWN_LINES)))
    page = render_config_page(make_scan([PARAMS]), package_dir=str(tmp_path))
    assert 'code-block' not in page
    assert '``rate``' in page


def test_source_outside_package(tmp_path):
    """A source path leading out of the package folder is not read."""
    (tmp_path / 'secret.yaml').write_text('a: 1\n')
    package = tmp_path / 'pkg'
    package.mkdir()
    entry = {'path': 'config/x.yaml', 'kind': 'yaml', 'source': '../secret.yaml'}
    page = render_config_page(make_scan([entry]), package_dir=str(package))
    assert 'code-block' not in page


def test_parse_config_files():
    """The scan file's config_files list is read; entries without a path are dropped."""
    data = {'format_version': 1, 'package': 'demo',
            'config_files': [{'path': 'config/a.yaml', 'kind': 'yaml'}, {'kind': 'yaml'}, 3]}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo')
    assert warnings == []
    assert [e['path'] for e in scan.config_files] == ['config/a.yaml']
    scan, warnings = parse_package_scan(dict(data, config_files={'a': 1}), '/p', 'demo')
    assert warnings == ["expected 'config_files' to be a list"]
