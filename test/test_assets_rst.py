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

"""Tests for the Assets page rendered from a package scan file."""

from docutils.core import publish_doctree
from docutils.utils import Reporter
from rosdoc2.verbs.build.assets_rst import MAX_TREE_LINKS, render_assets_page
from rosdoc2.verbs.build.package_scan import PackageScan, parse_package_scan

MODEL = {
    'path': 'urdf/demo.urdf.xacro', 'format': 'xacro', 'top_level': True,
    'arguments': [{'name': 'prefix', 'default': ''}, {'name': 'arm', 'default': 'ur5e'}],
    'launch_files': ['launch/view.launch.py'],
    'expanded': {
        'robot': 'demo', 'root': 'base_footprint', 'link_count': 3, 'joint_count': 2,
        'links': ['base_footprint', 'base_link', 'tool0'],
        'joints': [
            {'name': 'base_joint', 'type': 'fixed', 'parent': 'base_footprint',
             'child': 'base_link'},
            {'name': 'tool_joint', 'type': 'revolute', 'parent': 'base_link',
             'child': 'tool0'}]},
}
MACROS = {'path': 'urdf/arm_macro.xacro', 'format': 'xacro', 'top_level': False,
          'macros': [{'name': 'arm', 'params': ['prefix', '*origin']}]}
ASSETS = {
    'robot_models': [MODEL, MACROS],
    'semantic_models': [{'path': 'srdf/demo.srdf', 'robot': 'demo', 'groups': ['arm'],
                         'end_effectors': [{'name': 'hand', 'group': 'gripper',
                                            'parent_link': 'tool0'}]}],
    'worlds': [{'path': 'worlds/empty.world', 'names': ['default']}],
    'sim_models': [{'path': 'models/box', 'name': 'box', 'description': 'A box.'}],
    'maps': [{'path': 'maps/office.yaml', 'image': 'office.pgm', 'resolution': 0.05,
              'origin': [-1.0, -2.0, 0.0]}],
    'files': {'count': 4, 'by_extension': {'stl': 3, 'png': 1}, 'folders': ['meshes/']},
}


def make_scan(assets=None, **kwargs):
    """Return a PackageScan with an assets block."""
    return PackageScan(path='/scan/package_scan.yaml', package='demo', release_version='1.0',
                       assets=dict(assets or {}), **kwargs)


def parse(text):
    """Parse rst, failing on docutils errors."""
    return publish_doctree(text, settings_overrides={
        'report_level': Reporter.SEVERE_LEVEL + 1, 'halt_level': Reporter.SEVERE_LEVEL})


def test_nothing_to_show():
    """No page without assets."""
    assert render_assets_page(make_scan()) is None
    assert render_assets_page(make_scan({'robot_models': []})) is None


def test_page():
    """Every kind of asset gets its section."""
    scan = make_scan(ASSETS, launch_files=(
        {'name': 'view.launch.py', 'path': 'launch/view.launch.py'},))
    page = render_assets_page(scan)
    parse(page)
    for title in ('Robot Models', 'xacro Macro Files', 'MoveIt Semantic Models',
                  'Simulation Worlds', 'Simulation Models', 'Maps', 'Meshes and Other Files'):
        assert f'\n{title}\n---' in page
    # The model: arguments, how to load it, its link tree, the launch file using it.
    assert '* ``prefix`` (default empty)' in page
    assert '* ``arm`` (default ``ur5e``)' in page
    assert 'robot_description:="$(xacro $(ros2 pkg prefix --share demo)/urdf/demo.urdf.xacro)"' \
        in page
    assert 'has 3 links and 2 joints; the root link is ``base_footprint``.' in page
    assert '* ``base_footprint``\n\n  * ``base_link`` (joint ``base_joint``, fixed)\n\n' \
        '    * ``tool0`` (joint ``tool_joint``, revolute)' in page
    assert ':doc:`launch/view.launch.py </launch_files/launch/view_launch_py>`' in page
    # The macro file: its include line and macros.
    assert '<xacro:include filename="$(find demo)/urdf/arm_macro.xacro"/>' in page
    assert '* ``arm``: ``prefix *origin``' in page
    assert '* ``hand`` (group ``gripper``, on link ``tool0``)' in page
    assert 'world ``default``.' in page
    assert '0.05 m per cell' in page
    assert '4 more files' in page


def test_expand_error():
    """A model that could not be expanded says why."""
    model = dict(MODEL, expanded=None, expand_error='Undefined substitution argument name')
    page = render_assets_page(make_scan({'robot_models': [model]}))
    parse(page)
    assert 'could not be expanded' in page
    assert 'root link' not in page


def test_big_model_lists_links():
    """A model with more links than the tree limit lists them instead."""
    links = [f'link{i}' for i in range(MAX_TREE_LINKS + 1)]
    model = dict(MODEL, expanded={'root': 'link0', 'link_count': len(links), 'links': links,
                                  'joints': []})
    page = render_assets_page(make_scan({'robot_models': [model]}))
    assert 'Links: ``link0``' in page


def test_no_links():
    """A model that defines no links (only plugin settings) says so."""
    model = dict(MODEL, expanded={'robot': 'r', 'link_count': 0, 'joint_count': 0})
    page = render_assets_page(make_scan({'robot_models': [model]}))
    assert 'the model (robot ``r``) defines no links.' in page


def test_urdf_uses_cat():
    """A plain URDF is passed with cat, not xacro."""
    model = dict(MODEL, path='urdf/demo.urdf', format='urdf')
    page = render_assets_page(make_scan({'robot_models': [model]}))
    assert '"$(cat $(ros2 pkg prefix --share demo)/urdf/demo.urdf)"' in page


def test_model_sources(tmp_path):
    """Short model files are shown from the package source, in place of their arguments."""
    (tmp_path / 'urdf').mkdir()
    (tmp_path / 'urdf' / 'demo.urdf.xacro').write_text(
        '<robot xmlns:xacro="http://wiki.ros.org/xacro" name="demo">\n'
        '  <xacro:arg name="arm" default="ur5e"/>\n'
        '  <xacro:arm prefix=""/>\n</robot>\n')
    (tmp_path / 'urdf' / 'arm_macro.xacro').write_text('x\n' * 1000)  # too long to show
    models = [dict(MODEL, source='urdf/demo.urdf.xacro'),
              dict(MACROS, source='urdf/arm_macro.xacro'),
              dict(MODEL, path='urdf/gone.urdf.xacro', source='urdf/gone.urdf.xacro')]
    page = render_assets_page(make_scan({'robot_models': models}), str(tmp_path))
    parse(page)
    assert '.. code-block:: xml\n   :force:\n\n   <robot xmlns:xacro' in page
    assert '   <xacro:arm prefix=""/>' in page
    # shown models do not list their arguments again; the others keep their lists
    assert page.count('xacro arguments:') == 1
    assert 'Macros and their parameters:' in page
    # the expanded tree is still shown
    assert 'base_footprint' in page


def test_parse_assets():
    """The scan file's assets block is read."""
    data = {'format_version': 1, 'package': 'demo', 'assets': ASSETS}
    scan, warnings = parse_package_scan(data, '/scan/package_scan.yaml', 'demo')
    assert warnings == []
    assert scan.assets == ASSETS
    scan, warnings = parse_package_scan(dict(data, assets=['x']), '/p', 'demo')
    assert warnings == ["expected 'assets' to be a mapping"]
