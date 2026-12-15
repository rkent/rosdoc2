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

"""Tests for the Executables page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.executables_rst import render_executables_page
from rosdoc2.verbs.build.package_scan import PackageScan


def make_scan(executables, nodes=None, descriptions_by='openrouter/some-model'):
    return PackageScan(path='/scan/demo/package_scan.yaml', package='demo',
                       release_version='1.2.3', executables=tuple(executables),
                       nodes=nodes or {}, descriptions_by=descriptions_by)


TALKER = {
    'name': 'talker', 'path': 'lib/demo/talker', 'run': 'ros2 run demo talker',
    'nodes': ['talker.nodl.yaml'],
    'description': 'Publishes chatter.\n\nRuns until stopped; see `chatter` *topic*.',
    'kind': 'node', 'example': True,
}
TOOL = {
    'name': 'convert', 'path': 'lib/demo/convert', 'run': 'ros2 run demo convert',
    'description': 'Converts a bag file.', 'kind': 'tool',
    'usage': 'ros2 run demo convert <bag> [--rate HZ]',
    'arguments': [{'name': '<bag>', 'description': 'Input bag.', 'required': True},
                  {'name': '--rate', 'description': 'Rate in Hz.', 'required': False},
                  {'description': 'no name, skipped'}],
    'requirements': ['A bag file.', '', 3],
}
NODES = {'talker.nodl.yaml': {'executables': [{'name': 'talker', 'node': '/talker'}],
                              'nodl': {'nodl_version': 2}}}


def parse(text):
    """Parse rst like Sphinx would, failing on docutils errors (not on unknown roles)."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_no_executables():
    assert render_executables_page(make_scan([])) is None
    assert render_executables_page(make_scan([{'name': ' '}, {'path': 'x'}])) is None


def test_page_contents():
    page = render_executables_page(make_scan([TALKER, TOOL], NODES), node_pages={'talker'})
    assert page.startswith('.. GENERATED_CONTENT')
    assert 'Executables\n===========' in page
    assert 'written by a language model from the package' in page
    assert 'some\\-model' not in page
    assert 'version 1\\.2\\.3' in page
    # overview list, with the first paragraph of each description
    assert ('* :ref:`talker <rosdoc2-executable-demo-0>`: Publishes chatter\\. '
            '(node :doc:`/talker <node_interfaces/talker>`)') in page
    assert '* :ref:`convert <rosdoc2-executable-demo-1>`: Converts a bag file\\.' in page
    # sections
    assert ('.. _rosdoc2-executable-demo-0:\n\ntalker\n------\n\n'
            ':Node: :doc:`/talker <node_interfaces/talker>`\n\nPublishes chatter') in page
    assert 'see \\`chatter\\` \\*topic\\*' in page  # description text is escaped
    assert ':Run: ``ros2 run demo talker``' in page
    assert ':Installed at: ``lib/demo/talker``' in page
    assert ':Kind: runs ROS nodes\\, example' in page
    assert ':Usage: ``ros2 run demo convert <bag> [--rate HZ]``' in page
    assert ':Kind: command\\-line tool' in page
    assert '* ``<bag>`` (required): Input bag\\.' in page
    assert '* ``--rate``: Rate in Hz\\.' in page
    assert 'no name' not in page
    assert '**Requirements**\n\n* A bag file\\.' in page
    parse(page)


def test_node_without_page_is_not_linked():
    page = render_executables_page(make_scan([TALKER], NODES), node_pages=())
    assert ':Node: ``/talker``' in page
    assert ':doc:' not in page


def test_without_descriptions():
    bare = {'name': 'tool', 'path': 'bin/tool', 'run': None}
    page = render_executables_page(make_scan([bare], descriptions_by=''))
    assert 'language model' not in page
    assert ':Run:' not in page
    assert ':Installed at: ``bin/tool``' in page
    assert '* :ref:`tool <rosdoc2-executable-demo-0>`\n' in page
    parse(page)


def test_shared_name_uses_path():
    page = render_executables_page(make_scan([
        {'name': 'xacro', 'path': 'bin/xacro', 'run': None},
        {'name': 'xacro', 'path': 'lib/xacro/xacro', 'run': 'ros2 run xacro xacro'}]))
    assert 'bin\\/xacro\n---------' in page
    assert 'lib\\/xacro\\/xacro\n---------------' in page
    assert ':ref:`bin/xacro <rosdoc2-executable-demo-0>`' in page
    parse(page)


def test_unusual_name_is_not_a_ref():
    page = render_executables_page(make_scan([{'name': 'a b<c>', 'path': 'bin/a b<c>'}]))
    assert '* a b\\<c\\>' in page
    parse(page)


def test_several_nodes():
    entry = dict(TALKER, nodes=['talker.nodl.yaml', 'other.nodl.yaml'])
    page = render_executables_page(make_scan([entry], NODES), node_pages={'talker', 'other'})
    assert (':Nodes: :doc:`/talker <node_interfaces/talker>`, '
            ':doc:`other <node_interfaces/other>`') in page
    parse(page)
