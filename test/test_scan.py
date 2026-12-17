# Copyright 2024 R. Kent James <kent@caspia.com>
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

"""testing of builder.py using pytest."""

import argparse
import logging
import pathlib

import pytest
from rosdoc2.verbs.scan import impl as scan_impl
from rosdoc2.verbs.scan.impl import main_impl, prepare_arguments, select_released

from .utils import do_test_full_package

logger = logging.getLogger('rosdoc2.test.scan')
DATAPATH = pathlib.Path('test/packages')
OUTPUTPATH = 'scan_output'


@pytest.fixture(scope='module')
def module_dir(tmp_path_factory):
    tmp_path_factory.mktemp('scan_build', False)
    tmp_path_factory.mktemp('scan_cross_references', False)
    tmp_path_factory.mktemp(OUTPUTPATH, False)
    return tmp_path_factory.getbasetemp()


def do_scan_packages(package_path, work_path) -> None:
    build_dir = work_path / 'scan_build'
    output_dir = work_path / OUTPUTPATH
    cr_dir = work_path / 'scan_cross_references'

    # Create a top level parser
    parser = prepare_arguments(argparse.ArgumentParser())
    options = parser.parse_args([
        '-p', str(package_path),
        '-c', str(cr_dir),
        '-o', str(output_dir),
        '-d', str(build_dir),
    ])
    logger.info(f'*** scanning package(s) at {package_path} with options {options}')

    # run rosdoc2 on the package
    main_impl(options)


def test_scan(module_dir):
    """Test a package with C++, python, and docs."""
    output_dir = module_dir / OUTPUTPATH

    do_scan_packages(DATAPATH, module_dir)

    # make sure all packages made output
    for child in DATAPATH.iterdir():
        assert output_dir.joinpath(child.name).is_dir(), \
            f'output directory {output_dir} should have a subdirectory {child.name}'

    do_test_full_package(module_dir, output_path=OUTPUTPATH)


class _Package:

    def __init__(self, name):
        self.name = name


def test_select_released():
    """Packages are kept if their name is released, and the others reported."""
    packages = [_Package('a'), _Package('b'), _Package('c')]
    kept, skipped = select_released(packages, {'a', 'c', 'z'})
    assert [p.name for p in kept] == ['a', 'c']
    assert [p.name for p in skipped] == ['b']


def test_scan_released_only(tmp_path, monkeypatch):
    """With --released-only, packages the distribution does not release are skipped."""
    monkeypatch.setenv('ROS_DISTRO', 'testdistro')
    seen = []

    def released(ros_distro):
        seen.append(ros_distro)
        return {'minimum_package'}
    monkeypatch.setattr(scan_impl, 'released_packages', released)
    parser = prepare_arguments(argparse.ArgumentParser())
    options = parser.parse_args([
        '-p', str(DATAPATH), '-c', str(tmp_path / 'cr'), '-o', str(tmp_path / 'out'),
        '-d', str(tmp_path / 'build'), '--released-only'])
    main_impl(options)
    assert seen == ['testdistro']
    assert sorted(p.name for p in (tmp_path / 'out').iterdir()) == ['minimum_package']


def test_scan_released_only_needs_distro(tmp_path, monkeypatch):
    """--released-only fails clearly without ROS_DISTRO."""
    monkeypatch.delenv('ROS_DISTRO', raising=False)
    parser = prepare_arguments(argparse.ArgumentParser())
    options = parser.parse_args([
        '-p', str(DATAPATH), '-c', str(tmp_path / 'cr'), '-o', str(tmp_path / 'out'),
        '-d', str(tmp_path / 'build'), '--released-only'])
    with pytest.raises(RuntimeError, match='ROS_DISTRO'):
        main_impl(options)
