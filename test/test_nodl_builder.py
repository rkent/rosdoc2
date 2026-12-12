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
import importlib.util
import logging
import os
import pathlib
from types import SimpleNamespace

from catkin_pkg.package import parse_package
import pytest
from rosdoc2.verbs.build.builders.nodl_builder import find_nodl_files, nodl_title, NodlBuilder
from rosdoc2.verbs.build.inspect_package_for_settings import inspect_package_for_settings

PACKAGES_DIR = pathlib.Path(__file__).parent / 'packages'


def make_package(tmp_path, nodl_files=()):
    """Create a package directory with the given NoDL files, and a build context for it."""
    (tmp_path / 'package.xml').write_text('<package/>')
    for nodl_file in nodl_files:
        path = tmp_path / nodl_file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('nodl_version: 2\n')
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


def test_finds_files(tmp_path, caplog, monkeypatch):
    # Phase 1: the builder finds the documents but generates nothing yet.
    monkeypatch.setattr(importlib.util, 'find_spec', lambda name: object())
    context = make_package(tmp_path, ['nodl/talker.nodl.yaml', 'nodl/listener.nodl.yaml'])
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, context), tmp_path) is None
    assert 'Found 2 NoDL documents' in caplog.text
    assert 'listener, talker' in caplog.text


def test_warns_without_nodl_schema(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(importlib.util, 'find_spec', lambda name: None)
    context = make_package(tmp_path, ['nodl/talker.nodl.yaml'])
    with caplog.at_level(logging.WARNING, logger='rosdoc2'):
        assert build(NodlBuilder('nodl', {}, context), tmp_path) is None
    assert 'nodl_schema was not found' in caplog.text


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
