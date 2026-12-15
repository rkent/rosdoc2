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

"""Tests for the Launch Files page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.launch_rst import render_launch_page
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
    """No page without launch files."""
    assert render_launch_page(make_scan()) is None


def test_page():
    """Arguments, started nodes (linked when documented here), includes and notes."""
    page = render_launch_page(make_scan([BRINGUP, RVIZ, SAME_NAME]), {'talker', 'listener'})
    assert page.startswith('.. GENERATED_CONTENT by rosdoc2.verbs.build.launch_rst.')
    assert 'Launch Files\n============' in page
    assert r'released package \(version 1\.0\)' in page
    assert '* :ref:`launch/bringup_launch.py <rosdoc2-launch-demo-0>`' in page
    assert ':Run: ``ros2 launch demo bringup_launch.py``' in page
    assert '* ``use_sim_time`` (default ``false``): Use the simulation clock' in page
    assert '* ``map`` (required): Map file to load' in page
    assert '* ``namespace`` (default empty)' in page
    assert ('* ``log_level`` (default ``info``): Log level. One of ``info``, ``debug``. '
            '*(from an included launch file)*') in page
    assert '* ``demo talker``, node :doc:`/talker <node_interfaces/talker>`' in page
    assert '* ``demo helper``, as node ``/ns/helper`` (only under a condition)' in page
    assert ('* ``demo::Listener`` (component, in container ``my_container``), node '
            ':doc:`/listener <node_interfaces/listener>`') in page
    assert '* ``other_pkg driver``\n' in page
    assert '* ``cm spawner`` (started when another process starts or exits)' in page
    assert '* ``cm late`` (only under a condition; started after a delay)' in page
    assert ('**Runs**\n\n* ``gz sim -r $(find-pkg-share demo)/world.sdf`` '
            '(started after a delay)') in page
    assert '* :ref:`demo/launch/rviz_launch.py <rosdoc2-launch-demo-1>`' in page
    assert '* ``other_pkg/launch/x.launch.py``' in page
    assert 'created only when it is launched' in page
    assert 'It takes no arguments.' in page  # rviz_launch.py
    assert 'so give its full path to ``ros2 launch``' in page  # the second rviz_launch.py
    parse(page)


def test_no_links_without_node_pages():
    """Without node pages the started nodes are named, not linked."""
    page = render_launch_page(make_scan([BRINGUP]))
    assert '* ``demo talker``, as node ``talker``' in page
    assert ':doc:' not in page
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
    """Descriptions from the language model: summary in the list, details, marks, note."""
    scan = make_scan([DESCRIBED, RVIZ])
    scan.descriptions_by = 'openrouter/anthropic/claude-haiku-5.5'
    page = render_launch_page(scan)
    assert '* :ref:`launch/sim_launch.py <rosdoc2-launch-demo-0>`: Starts the demo simulation\\.' \
        in page
    assert 'Starts the demo simulation\\.\n\nIt spawns a robot in Gazebo\\.' in page
    assert ':Kind: example' in page
    assert '**Requirements**\n\n* A GPU\\.' in page
    assert '* ``world`` (default ``empty.sdf``): World file to load †' in page
    assert '* ``gui`` (default ``true``): Show the GUI\n' in page
    assert 'written by a language model' in page and 'marked †' in page
    assert 'language model' not in render_launch_page(make_scan([RVIZ]))
    parse(page)
