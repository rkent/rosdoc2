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

"""Tests for the Environment Variables page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.environment_rst import render_environment_page
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

HOOKS = [
    {'hook': 'environment/0.check', 'script': 'if [ -n "$X" ]; then\n  echo hi\nfi'},
    {'hook': 'environment/1.distro', 'variables': [
        {'name': 'ROS_DISTRO', 'operation': 'set', 'value': 'jazzy'},
        {'name': 'RANGE', 'operation': 'set if unset', 'value': 'SUBNET'}]},
    {'hook': 'environment/vendor', 'variables': [
        {'name': 'LD_LIBRARY_PATH', 'operation': 'prepend',
         'value': '<prefix>/opt/v/lib', 'if_exists': True},
        {'name': 'LD_LIBRARY_PATH', 'operation': 'prepend',
         'value': '<prefix>/opt/v/lib64', 'if_exists': True, 'installed': False},
        {'name': 'GZ_SIM_RESOURCE_PATH', 'operation': 'prepend',
         'value': '<prefix>/share/v/models', 'installed': False}]},
]


def make_scan(environment=()):
    """Return a PackageScan with environment hooks."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       environment=tuple(environment))


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No page without hooks, or with hooks that set nothing."""
    assert render_environment_page(make_scan()) is None
    assert render_environment_page(make_scan([{'hook': 'environment/x'}])) is None


def test_page():
    """Variables in order with what each hook does, and scripts shown."""
    page = render_environment_page(make_scan(HOOKS))
    parse(page)
    assert '* ``ROS_DISTRO``: sets it to ``jazzy`` (hook ``environment/1.distro``).' in page
    assert '* ``RANGE``: sets it to ``SUBNET`` if it is not set already' in page
    # Two changes to one variable are listed under it.
    assert '* ``LD_LIBRARY_PATH``:\n\n  * prepends ``<prefix>/opt/v/lib`` ' \
        '(if it exists; hook ``environment/vendor``)' in page
    # Paths the released package does not install are marked.
    assert 'prepends ``<prefix>/opt/v/lib64`` (only if it exists, and the released package ' \
        'does not install it, so this has no effect; hook ``environment/vendor``)' in page
    assert 'prepends ``<prefix>/share/v/models`` (the released package does not install ' \
        'it; hook' in page
    assert page.index('``ROS_DISTRO``') < page.index('``LD_LIBRARY_PATH``')
    assert '``environment/0.check.sh``:\n\n.. code-block:: bash\n\n   if [ -n "$X" ]; then' \
        in page


def test_parse_environment():
    """The scan file's environment list is read."""
    data = {'format_version': 1, 'package': 'demo', 'environment': HOOKS + [{'x': 1}]}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo')
    assert warnings == []
    assert list(scan.environment) == HOOKS
    scan, warnings = parse_package_scan(dict(data, environment={'a': 1}), '/p', 'demo')
    assert warnings == ["expected 'environment' to be a list"]
