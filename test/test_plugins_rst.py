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

"""Tests for the Plugins page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan
from rosdoc2.verbs.build.plugins_rst import page_title, render_plugins_page

GOAL = {'type': 'demo::SimpleGoalChecker', 'name': 'demo::SimpleGoalChecker',
        'base_class': 'nav2_core::GoalChecker', 'description': 'Checks the *goal* window.',
        'host': 'nav2_core', 'library': 'simple_goal_checker', 'mechanism': 'pluginlib'}
PROGRESS = dict(GOAL, type='demo::ProgressChecker', name='demo::ProgressChecker',
                base_class='nav2_core::ProgressChecker', description='')
DISPLAY = {'type': 'demo::displays::AxesDisplay', 'name': 'demo/Axes',
           'base_class': 'rviz_common::Display', 'description': 'Displays axes.',
           'host': 'rviz_common', 'mechanism': 'pluginlib'}
VERB = {'type': 'demo.verb.bw:BwVerb', 'name': 'bw', 'host': 'ros2topic.verb',
        'mechanism': 'entry point'}
RQT = {'type': 'demo.plot.Plot', 'name': 'Plot', 'base_class': 'rqt_gui_py::Plugin',
       'host': 'rqt_gui', 'mechanism': 'package.xml export'}


def make_scan(plugins=(), components=()):
    """Return a PackageScan with plugins and components."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       plugins=tuple(plugins), components=tuple(components))


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No page without plugins or components."""
    assert render_plugins_page(make_scan()) is None


def test_page():
    """Plugins are grouped by host and base class; components get their own section."""
    page = render_plugins_page(make_scan([DISPLAY, GOAL, PROGRESS, VERB, RQT],
                                         ['demo::Server']))
    assert 'Plugins and Components\n======================' in page
    assert 'version 1\\.0' in page
    assert 'language model' not in page
    # hosts in name order
    hosts = ['nav2\\_core\n----------', 'ros2topic\\.verb\n', 'rqt\\_gui\n',
             'rviz\\_common\n']
    positions = [page.index(h) for h in hosts]
    assert positions == sorted(positions)
    assert 'Loaded with pluginlib by ``nav2_core``.' in page
    assert 'Base class ``nav2_core::GoalChecker``:\n\n* ``demo::SimpleGoalChecker``: ' \
        'Checks the \\*goal\\* window\\.' in page
    assert 'Base class ``nav2_core::ProgressChecker``:\n\n* ``demo::ProgressChecker``\n' in page
    # a name that differs from the class shows both
    assert '* ``demo/Axes`` (``demo::displays::AxesDisplay``): Displays axes\\.' in page
    assert 'Python entry points in the group ``ros2topic.verb``.' in page
    assert '* ``bw`` (``demo.verb.bw:BwVerb``)' in page
    assert "Loaded by ``rqt_gui``, which finds them through this package's package.xml." \
        in page
    assert 'Components\n----------' in page
    assert '``ros2 component load <container> demo <class>``' in page
    assert '* ``demo::Server``' in page
    parse(page)


def test_components_only():
    """A package with only components still gets the page."""
    page = render_plugins_page(make_scan(components=['demo::Server']))
    assert page_title(make_scan(components=['demo::Server'])) == 'Components'
    assert 'Components\n==========' in page
    assert '----------' not in page
    assert 'These components were found' in page
    assert 'plugin description files' not in page
    parse(page)


def test_pytest_plugins():
    """The pytest plugins get a section of their own."""
    plugin = {'name': 'demo', 'type': 'demo.pytest_marker', 'base_class': '',
              'description': '', 'host': 'pytest11', 'library': '',
              'mechanism': 'entry point'}
    page = render_plugins_page(make_scan([plugin]))
    parse(page)
    assert 'pytest\n------' in page
    assert 'pytest loads them in every test run' in page
    assert '* ``demo`` (``demo.pytest_marker``)' in page
    assert 'Python entry points in the group' not in page


def test_page_title():
    """The title says what the page lists."""
    assert page_title(make_scan([DISPLAY])) == 'Plugins'
    assert page_title(make_scan(components=['demo::Server'])) == 'Components'
    assert page_title(make_scan([DISPLAY], ['demo::Server'])) == 'Plugins and Components'
    page = render_plugins_page(make_scan([DISPLAY]))
    assert page.split('\n\n')[1] == 'Plugins\n======='
    assert 'Components' not in page


def test_parse_plugins_and_components():
    """The scan file's plugins and components are read, skipping malformed entries."""
    scan, warnings = parse_package_scan({
        'format_version': 1, 'package': 'p',
        'plugins': [GOAL, {'name': 'no type'}, 'text', {'type': ' '}],
        'components': ['p::Node', 3]}, 'x.yaml', 'p')
    assert warnings == []
    assert scan.plugins == (GOAL,)
    assert scan.components == ('p::Node', '3')
    _, warnings = parse_package_scan(
        {'format_version': 1, 'package': 'p', 'plugins': {'a': 1}}, 'x.yaml', 'p')
    assert warnings == ["expected 'plugins' to be a list"]


def test_components_link_their_nodes():
    """A component that creates a documented node links to the node's page."""
    scan = PackageScan(
        path='/scan/package_scan.yaml', package='demo', components=('demo::Talker', 'demo::Other'),
        nodes={'talker.nodl.yaml': {'components': [{'class': 'demo::Talker', 'node': '/talker'}],
                                    'executables': []},
               'x__talker.nodl.yaml': {
                   'components': [{'class': 'demo::Talker', 'node': '/talker'}],
                   'executables': [{'name': 'x', 'node': '/talker'}]}})
    page = render_plugins_page(scan, {'talker'})
    assert '* ``demo::Talker`` (node :doc:`/talker <node_interfaces/talker>`)' in page
    assert '* ``demo::Other``\n' in page + '\n'
    unlinked = render_plugins_page(scan)
    assert '* ``demo::Talker`` (node ``/talker``)' in unlinked
