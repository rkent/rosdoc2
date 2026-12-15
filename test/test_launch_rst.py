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

"""Tests for the launch file pages rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.launch_rst import (
    launch_docname, render_launch_overview, render_launch_pages)
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

BRINGUP = {
    'name': 'bringup_launch.py', 'path': 'launch/bringup_launch.py',
    'run': 'ros2 launch demo bringup_launch.py', 'loaded': True,
    'arguments': [
        {'name': 'use_sim_time', 'default': 'false', 'description': 'Use the simulation clock'},
        {'name': 'map', 'description': 'Map file to load'},
        {'name': 'namespace', 'default': ''},
        {'name': 'log_level', 'default': 'info', 'choices': ['info', 'debug'],
         'description': 'Log level', 'from_include': True}],
    'nodes': [
        {'package': 'demo', 'executable': 'talker', 'name': 'talker'},
        {'package': 'demo', 'executable': 'helper', 'name': 'helper', 'namespace': '/ns',
         'conditional': True},
        {'package': 'demo', 'plugin': 'demo::Listener', 'name': 'listener',
         'container': 'my_container'},
        {'package': 'other_pkg', 'executable': 'driver'},
        {'package': 'cm', 'executable': 'spawner', 'trigger': 'event'},
        {'package': 'cm', 'executable': 'late', 'trigger': 'timer', 'conditional': True}],
    'processes': [{'command': 'gz sim -r $(find-pkg-share demo)/world.sdf', 'trigger': 'timer'}],
    'includes': ['demo/launch/rviz_launch.py', 'other_pkg/launch/x.launch.py'],
    'opaque': True,
}
RVIZ = {'name': 'rviz_launch.py', 'path': 'launch/rviz_launch.py',
        'run': 'ros2 launch demo rviz_launch.py', 'loaded': True}
DESCRIBED = {'name': 'sim_launch.py', 'path': 'launch/sim_launch.py',
             'run': 'ros2 launch demo sim_launch.py', 'loaded': True, 'example': True,
             'description': 'Starts the demo simulation.\n\nIt spawns a robot in Gazebo.',
             'requirements': ['A GPU.'],
             'arguments': [{'name': 'world', 'default': 'empty.sdf',
                            'description': 'World file to load', 'generated': True},
                           {'name': 'gui', 'default': 'true', 'description': 'Show the GUI'}]}
SAME_NAME = {'name': 'rviz_launch.py', 'path': 'launch/old/rviz_launch.py', 'run': None,
             'loaded': False}
NODES = {
    'talker.nodl.yaml': {'executables': [{'name': 'talker', 'node': '/talker'}]},
    'x__listener.nodl.yaml': {'executables': [{'name': 'x', 'node': '/listener'}],
                              'components': [{'class': 'demo::Listener', 'node': '/listener'}]},
    'listener.nodl.yaml': {'executables': [],
                           'components': [{'class': 'demo::Listener', 'node': '/listener'}]},
}


def make_scan(launch_files=()):
    """Return a PackageScan with launch files and two documented nodes."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       launch_files=tuple(launch_files), nodes=dict(NODES))


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No pages and no list without launch files."""
    assert render_launch_pages(make_scan()) == {}
    assert render_launch_overview(make_scan()) is None


def test_docnames():
    """Each launch file gets a page named after its path under share."""
    assert launch_docname(BRINGUP) == 'launch_files/launch/bringup_launch_py'
    assert launch_docname(SAME_NAME) == 'launch_files/launch/old/rviz_launch_py'
    pages = render_launch_pages(make_scan([BRINGUP, RVIZ, SAME_NAME]))
    assert sorted(pages) == ['launch_files/launch/bringup_launch_py',
                             'launch_files/launch/old/rviz_launch_py',
                             'launch_files/launch/rviz_launch_py']


def test_page():
    """Arguments, started nodes (linked when documented here), includes and notes."""
    pages = render_launch_pages(make_scan([BRINGUP, RVIZ, SAME_NAME]), {'talker', 'listener'})
    page = pages['launch_files/launch/bringup_launch_py']
    assert page.startswith(':orphan:\n\n.. GENERATED_CONTENT by rosdoc2.verbs.build.launch_rst.')
    assert 'launch\\/bringup\\_launch\\.py\n===' in page
    assert r'This launch file was found by installing the released package \(version 1\.0\)' \
        in page
    assert ':Package: demo\n:Run: ``ros2 launch demo bringup_launch.py``' in page
    assert 'Arguments\n---------' in page
    assert '* ``use_sim_time`` (default ``false``): Use the simulation clock' in page
    assert '* ``map`` (required): Map file to load' in page
    assert '* ``namespace`` (default empty)' in page
    assert ('* ``log_level`` (default ``info``): Log level. One of ``info``, ``debug``. '
            '*(from an included launch file)*') in page
    assert '* ``demo talker``, node :doc:`/talker </node_interfaces/talker>`' in page
    assert '* ``demo helper``, as node ``/ns/helper`` (only under a condition)' in page
    assert ('* ``demo::Listener`` (component, in container ``my_container``), node '
            ':doc:`/listener </node_interfaces/listener>`') in page
    assert '* ``other_pkg driver``\n' in page
    assert '* ``cm spawner`` (started when another process starts or exits)' in page
    assert '* ``cm late`` (only under a condition; started after a delay)' in page
    assert ('Runs\n----\n\n* ``gz sim -r $(find-pkg-share demo)/world.sdf`` '
            '(started after a delay)') in page
    assert ('* :doc:`demo/launch/rviz_launch.py </launch_files/launch/rviz_launch_py>`'
            in page)
    assert '* ``other_pkg/launch/x.launch.py``' in page
    assert 'created only when it is launched' in page
    assert 'language model' not in page
    parse(page)
    assert 'It takes no arguments.' in pages['launch_files/launch/rviz_launch_py']
    assert 'so give its full path to ``ros2 launch``' in \
        pages['launch_files/launch/old/rviz_launch_py']
    for text in pages.values():
        parse(text)


def test_overview():
    """The main page lists each launch file's page with its summary."""
    overview = render_launch_overview(make_scan([DESCRIBED, RVIZ]))
    assert overview == (
        '* :doc:`launch/sim_launch.py </launch_files/launch/sim_launch_py>`: '
        'Starts the demo simulation\\.\n'
        '* :doc:`launch/rviz_launch.py </launch_files/launch/rviz_launch_py>`')
    parse(overview)


def test_no_links_without_node_pages():
    """Without node pages the started nodes are named, not linked."""
    page = render_launch_pages(make_scan([BRINGUP]))['launch_files/launch/bringup_launch_py']
    assert '* ``demo talker``, as node ``talker``' in page
    assert ':doc:`/talker' not in page
    parse(page)


def test_parse_launch_files():
    """The scan file's launch files are read, skipping entries without a name."""
    scan, warnings = parse_package_scan(
        {'format_version': 1, 'package': 'p',
         'launch_files': [{'name': 'a_launch.py', 'path': 'launch/a_launch.py'}, {'path': 'x'},
                          'bad']}, 'x.yaml', 'p')
    assert warnings == []
    assert [e['name'] for e in scan.launch_files] == ['a_launch.py']
    _, warnings = parse_package_scan(
        {'format_version': 1, 'package': 'p', 'launch_files': {'a': 1}}, 'x.yaml', 'p')
    assert warnings == ["expected 'launch_files' to be a list"]


def test_descriptions():
    """Descriptions from the language model: details, marks and the note."""
    scan = make_scan([DESCRIBED, RVIZ])
    scan.descriptions_by = 'openrouter/anthropic/claude-haiku-5.5'
    pages = render_launch_pages(scan)
    page = pages['launch_files/launch/sim_launch_py']
    assert 'Starts the demo simulation\\.\n\nIt spawns a robot in Gazebo\\.' in page
    assert ':Kind: example' in page
    assert 'Requirements\n------------\n\n* A GPU\\.' in page
    assert '* ``world`` (default ``empty.sdf``): World file to load †' in page
    assert '* ``gui`` (default ``true``): Show the GUI\n' in page
    assert 'Its description was written by a language model' in page and 'marked †' in page
    assert 'language model' not in pages['launch_files/launch/rviz_launch_py']
    parse(page)
