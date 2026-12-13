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

import argparse
import logging
import os
import pathlib
import sys
from types import SimpleNamespace

from catkin_pkg.package import parse_package
import pytest
from rosdoc2.verbs.build.builders.nodl_builder import find_nodl_files, nodl_title, NodlBuilder
from rosdoc2.verbs.build.inspect_package_for_settings import inspect_package_for_settings

PACKAGES_DIR = pathlib.Path(__file__).parent / 'packages'

try:
    import nodl_schema  # noqa: F401
    HAVE_NODL_SCHEMA = True
except ImportError:
    HAVE_NODL_SCHEMA = False
needs_nodl_schema = pytest.mark.skipif(
    not HAVE_NODL_SCHEMA, reason='nodl_schema is not importable (needs a sourced ROS environment)')

EMPTY_NODL = 'nodl_version: 2\n'


def make_package(tmp_path, nodl_files=()):
    """
    Create a package directory with NoDL files, and a build context for it.

    :param nodl_files: file names, or a dict of {file name: content}. Files given only by name
        are valid, empty NoDL documents.
    """
    (tmp_path / 'package.xml').write_text('<package/>')
    if not isinstance(nodl_files, dict):
        nodl_files = {name: EMPTY_NODL for name in nodl_files}
    for nodl_file, content in nodl_files.items():
        path = tmp_path / nodl_file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return SimpleNamespace(
        configuration_file_path='<test>',
        package=SimpleNamespace(name='my_pkg', filename=str(tmp_path / 'package.xml')),
        use_nodl=True,
    )


def build(builder, tmp_path):
    return builder.build(
        doc_build_folder=str(tmp_path / 'build'),
        output_staging_directory=str(tmp_path / 'staging'))


def test_find_nodl_files(tmp_path):
    for name in ['b.nodl.yaml', 'sub/a.nodl.yml', 'c.nodl.json', 'readme.md', 'd.yaml']:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('')
    assert find_nodl_files(str(tmp_path)) == ['b.nodl.yaml', 'c.nodl.json', 'sub/a.nodl.yml']


def test_find_nodl_files_missing_dir(tmp_path):
    assert find_nodl_files(str(tmp_path / 'missing')) == []


def test_nodl_title():
    assert nodl_title('talker.nodl.yaml') == 'talker'
    assert nodl_title('sub/listener__listener.nodl.yml') == 'listener__listener'
    assert nodl_title('node.nodl.json') == 'node'


def test_defaults(tmp_path):
    builder = NodlBuilder('nodl', {}, make_package(tmp_path))
    assert builder.name == 'my_pkg Node Interfaces'
    assert builder.output_dir == 'generated/nodl'
    assert builder.nodl_input_dir == 'nodl'


def test_nodl_input_dir(tmp_path):
    context = make_package(tmp_path, ['interfaces/talker.nodl.yaml'])
    builder = NodlBuilder('nodl', {'nodl_input_dir': 'interfaces'}, context)
    assert builder.nodl_input_dir == 'interfaces'


def test_nodl_input_dir_missing(tmp_path):
    with pytest.raises(RuntimeError, match='nodl_input_dir'):
        NodlBuilder('nodl', {'nodl_input_dir': 'missing'}, make_package(tmp_path))


def test_unknown_key(tmp_path):
    with pytest.raises(RuntimeError, match="does not support key 'bogus'"):
        NodlBuilder('nodl', {'bogus': 1}, make_package(tmp_path))


def test_skipped_when_disabled(tmp_path, caplog):
    context = make_package(tmp_path, ['nodl/talker.nodl.yaml'])
    context.use_nodl = False
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, context), tmp_path) is None
    assert 'Found' not in caplog.text


def test_no_files_is_quiet(tmp_path, caplog):
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, make_package(tmp_path)), tmp_path) is None
    assert caplog.text == ''


def test_warns_without_nodl_schema(tmp_path, caplog, monkeypatch):
    # A None entry in sys.modules makes importing that module raise ImportError.
    monkeypatch.setitem(sys.modules, 'nodl_schema', None)
    context = make_package(tmp_path, ['nodl/talker.nodl.yaml'])
    with caplog.at_level(logging.WARNING, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, context), tmp_path) is None
    assert 'nodl_schema could not be imported' in caplog.text


TALKER = """\
nodl_version: 2
description: |-
  Publishes chatter.

  Once per second.
include:
- ref: local://../shared/base.nodl.yaml
publishers:
- name: /chatter
  type: std_msgs/msg/String
  qos:
    history: KEEP_LAST
    depth: 7
    reliability: RELIABLE
"""

BASE = """\
nodl_version: 2
parameters:
  use_sim_time:
    type: bool
    default_value: false
"""

LISTENER = """\
nodl_version: 2
description: Listens to chatter.
subscriptions:
- name: /chatter
  type: std_msgs/msg/String
  qos:
    history: SYSTEM_DEFAULT
    reliability: SYSTEM_DEFAULT
"""


@needs_nodl_schema
def test_builds_pages(tmp_path, caplog):
    context = make_package(tmp_path, {
        'nodl/talker.nodl.yaml': TALKER,
        'nodl/sub/listener.nodl.yaml': LISTENER,
        'nodl/broken.nodl.yaml': 'nodl_version: 2\npublishers: not a list\n',
        'shared/base.nodl.yaml': BASE,
    })
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        output_dir = build(NodlBuilder('nodl', {}, context), tmp_path)
    assert output_dir == str(tmp_path / 'build' / 'nodl_output')
    assert sorted(str(p.relative_to(output_dir)) for p in pathlib.Path(output_dir).rglob('*')) \
        == ['index.rst', 'sub', 'sub/listener.rst', 'talker.rst']

    assert "Unable to load NoDL document '" in caplog.text
    assert 'broken.nodl.yaml' in caplog.text
    assert 'Failed validating' not in caplog.text  # only the jsonschema message, not its detail
    assert 'Generated node interface documentation for 2 NoDL documents' in caplog.text

    talker = (pathlib.Path(output_dir) / 'talker.rst').read_text()
    assert talker.startswith(
        '.. Generated by rosdoc2 from the NoDL document nodl/talker.nodl.yaml\n\ntalker\n======\n')
    assert '* ``local://../shared/base.nodl.yaml``' in talker  # include note
    assert '``use_sim_time``' in talker  # parameter merged from the include
    assert 'KEEP\\_LAST\\(7\\)\\, RELIABLE' in talker  # QoS summary

    index = (pathlib.Path(output_dir) / 'index.rst').read_text()
    assert '   talker\n' in index
    assert '   sub/listener\n' in index
    assert 'broken' not in index


@needs_nodl_schema
def test_executables(tmp_path, caplog):
    context = make_package(tmp_path, {
        'nodl/talker.nodl.yaml': TALKER,
        'nodl/sub/listener.nodl.yaml': LISTENER,
        'nodl/broken.nodl.yaml': 'nodl_version: 2\npublishers: not a list\n',
        'shared/base.nodl.yaml': BASE,
        'nodl/executables.yaml': """\
version: 1
documents:
  talker.nodl.yaml:
    executables:
      - name: talker_node
        node: /talker
      - name: demo
        node: /talker
  sub/listener.nodl.yaml:
    executables:
      - name: demo
        node: /listener
  broken.nodl.yaml:
    executables:
      - name: broken_node
  missing.nodl.yaml:
    executables:
      - name: missing_node
""",
    })
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        output_dir = pathlib.Path(build(NodlBuilder('nodl', {}, context), tmp_path))
    assert sorted(str(p.relative_to(output_dir)) for p in output_dir.rglob('*.rst')) == [
        '_executables/demo.rst', 'index.rst', 'sub/listener.rst', 'talker.rst']
    # broken.nodl.yaml could not be loaded, which was reported once; only the unknown document
    # is reported for executables.yaml.
    assert "'missing.nodl.yaml' is not a NoDL document in this directory" in caplog.text
    assert 'broken_node' not in caplog.text

    talker = (output_dir / 'talker.rst').read_text()
    # In the order of executables.yaml.
    assert ('Started by:\n\n'
            '* ``ros2 run my_pkg talker_node``, as node ``/talker``\n'
            '* ``ros2 run my_pkg demo``, as node ``/talker``\n') in talker
    index = (output_dir / 'index.rst').read_text()
    assert '   demo <_executables/demo>\n   talker_node <talker>\n' in index
    assert 'Other nodes' not in index
    demo = (output_dir / '_executables' / 'demo.rst').read_text()
    assert '   /listener <../sub/listener>\n   /talker <../talker>\n' in demo


@needs_nodl_schema
def test_unreadable_executables(tmp_path, caplog):
    context = make_package(tmp_path, {
        'nodl/talker.nodl.yaml': TALKER,
        'shared/base.nodl.yaml': BASE,
        'nodl/executables.yaml': 'version: 1\ndocuments: [unclosed\n',
    })
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        output_dir = pathlib.Path(build(NodlBuilder('nodl', {}, context), tmp_path))
    assert 'executables will not be documented' in caplog.text
    assert 'Started by' not in (output_dir / 'talker.rst').read_text()
    assert '   talker\n' in (output_dir / 'index.rst').read_text()


@needs_nodl_schema
def test_no_loadable_documents(tmp_path, caplog):
    context = make_package(tmp_path, {'nodl/broken.nodl.yaml': 'nodl_version: 99\n'})
    with caplog.at_level(logging.WARNING, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, context), tmp_path) is None
    assert 'None of the NoDL documents could be loaded' in caplog.text


@needs_nodl_schema
def test_duplicate_names(tmp_path, caplog):
    context = make_package(tmp_path, ['nodl/talker.nodl.json', 'nodl/talker.nodl.yaml'])
    with caplog.at_level(logging.WARNING, logger='rosdoc2'):
        output_dir = build(NodlBuilder('nodl', {}, context), tmp_path)
    assert "Skipping NoDL document 'talker.nodl.yaml'" in caplog.text
    assert sorted(os.listdir(output_dir)) == ['index.rst', 'talker.rst']


def builder_types(package_name):
    package = parse_package(os.path.join(PACKAGES_DIR, package_name, 'package.xml'))
    options = argparse.Namespace(yaml_extend=None)
    _, builders = inspect_package_for_settings(package, options)
    return [builder.builder_type for builder in builders]


def test_nodl_builder_in_default_config():
    # minimum_package has no rosdoc2.yaml, so it uses the default config.
    assert builder_types('minimum_package') == ['doxygen', 'cminx', 'nodl', 'sphinx']


def test_nodl_builder_added_by_default():
    # basic_cpp has a rosdoc2.yaml with no nodl builder.
    assert builder_types('basic_cpp') == ['doxygen', 'nodl', 'sphinx']


def test_nodl_builder_added_to_user_config():
    # cminx_package has a rosdoc2.yaml with no nodl builder and use_cminx true.
    assert builder_types('cminx_package') == ['doxygen', 'cminx', 'nodl', 'sphinx']
