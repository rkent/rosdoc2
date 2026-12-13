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

"""Tests of reading executables.yaml. These do not need nodl_schema."""

import pytest
from rosdoc2.verbs.build.nodl.executables import parse_executables
from rosdoc2.verbs.build.nodl.summary import ExecutableRow
import yaml

FOUND = ['talker.nodl.yaml', 'sub/listener.nodl.yaml', 'broken.nodl.yaml']
LOADED = ['talker.nodl.yaml', 'sub/listener.nodl.yaml']


def parse(text):
    return parse_executables(yaml.safe_load(text), FOUND, LOADED)


def test_valid():
    executables, warnings = parse("""\
version: 1
documents:
  talker.nodl.yaml:
    executables:
      - name: talker
        node: /talker
      - name: driver
        package: other_pkg
        future_field: ignored
  sub/listener.nodl.yaml:
    executables:
      - name: listener
""")
    assert warnings == []
    assert executables == {
        'talker.nodl.yaml': (
            ExecutableRow(name='talker', node='/talker'),
            ExecutableRow(name='driver', package='other_pkg'),
        ),
        'sub/listener.nodl.yaml': (ExecutableRow(name='listener'),),
    }


def test_document_not_loaded_is_ignored_quietly():
    executables, warnings = parse("""\
version: 1
documents:
  broken.nodl.yaml:
    executables:
      - name: broken
""")
    assert executables == {}
    assert warnings == []


@pytest.mark.parametrize(('text', 'warning'), [
    ('[1, 2]', 'expected a mapping, found list'),
    ('documents: {}', 'unsupported version None, expected 1'),
    ('version: 2', 'unsupported version 2, expected 1'),
    ('version: 1\ndocuments: [a]', "expected 'documents' to be a mapping, found list"),
])
def test_file_errors(text, warning):
    assert parse(text) == ({}, [warning])


def test_empty_documents():
    assert parse('version: 1\n') == ({}, [])


@pytest.mark.parametrize(('block', 'warning'), [
    ("'missing.nodl.yaml': {executables: [{name: x}]}",
     "'missing.nodl.yaml' is not a NoDL document in this directory"),
    ("'talker.nodl.yaml': [{name: x}]",
     "'talker.nodl.yaml': expected an 'executables' list"),
    ("'talker.nodl.yaml': {executables: {name: x}}",
     "'talker.nodl.yaml': expected an 'executables' list"),
    ("'talker.nodl.yaml': {executables: [x]}",
     "'talker.nodl.yaml': executable 1: expected a mapping, found str"),
    ("'talker.nodl.yaml': {executables: [{node: /x}]}",
     "'talker.nodl.yaml': executable 1: 'name' is required"),
    ("'talker.nodl.yaml': {executables: [{name: ''}]}",
     "'talker.nodl.yaml': executable 1: 'name' is required"),
    ("'talker.nodl.yaml': {executables: [{name: x, node: 3}]}",
     "'talker.nodl.yaml': executable 1: expected 'node' to be a string, found int"),
])
def test_entry_errors(block, warning):
    assert parse(f'version: 1\ndocuments: {{{block}}}\n') == ({}, [warning])


def test_bad_entries_are_skipped_and_good_ones_kept():
    executables, warnings = parse("""\
version: 1
documents:
  talker.nodl.yaml:
    executables:
      - name: talker
      - package: no_name
""")
    assert executables == {'talker.nodl.yaml': (ExecutableRow(name='talker'),)}
    assert warnings == ["'talker.nodl.yaml': executable 2: 'name' is required"]
