# Copyright 2027 Open Source Robotics Foundation, Inc.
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

"""Tests of the choice of inventories for cross references."""

import argparse
import os

from rosdoc2.verbs.build.impl import prepare_arguments
from rosdoc2.verbs.build.intersphinx_mapping import create_intersphinx_mapping

BASE_URL = 'https://example.com/p'


def local_inventory(path, relative_root=''):
    return {'inventory_file': path, 'location_data': {'relative_root': relative_root}}


def test_local_then_remote():
    """A local inventory is tried before the one at the URL."""
    path = os.path.join('cross_reference', 'foo', 'objects.inv')
    mapping = create_intersphinx_mapping(BASE_URL, {'foo': local_inventory(path)}, {'foo'})
    assert mapping == {'foo': (f'{BASE_URL}/foo/', (os.path.abspath(path), None))}


def test_local_relative_root():
    """The location of a local inventory's documentation is respected."""
    mapping = create_intersphinx_mapping(
        BASE_URL, {'foo': local_inventory('/foo/objects.inv', 'sub')}, set())
    assert mapping['foo'][0] == f'{BASE_URL}/foo/sub'


def test_remote_only():
    """A package without a local inventory uses the one at the URL."""
    mapping = create_intersphinx_mapping(BASE_URL + '/', {}, {'foo', 'bar'})
    assert mapping == {
        'bar': (f'{BASE_URL}/bar/', None),
        'foo': (f'{BASE_URL}/foo/', None),
    }


def test_default_base_url(monkeypatch):
    """The default URL is of the ROS distribution in use."""
    def default_base_url():
        return prepare_arguments(argparse.ArgumentParser()).parse_args(['-p', '.']).base_url

    monkeypatch.setenv('ROS_DISTRO', 'jazzy')
    assert default_base_url() == 'https://docs.ros.org/en/jazzy/p'
    monkeypatch.delenv('ROS_DISTRO')
    assert default_base_url() == 'https://docs.ros.org/en/rolling/p'
