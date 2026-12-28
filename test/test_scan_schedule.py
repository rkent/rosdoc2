# Copyright 2026 R. Kent James <kent@caspia.com>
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

"""Tests of the order in which scan builds packages."""

import argparse
import os
import signal
import subprocess
import sys
import time

from catkin_pkg.package import Dependency
from catkin_pkg.package import Package
from rosdoc2.verbs.scan.impl import main_impl, prepare_arguments
from rosdoc2.verbs.scan.schedule import create_sorter
from rosdoc2.verbs.scan.schedule import dependency_graph
from rosdoc2.verbs.scan.schedule import run_in_order


def package(name, *depends):
    return Package(name=name, build_depends=[Dependency(d) for d in depends])


def static_order(graph):
    sorter, ignored = create_sorter(graph)
    order = []
    while sorter.is_active():
        for node in sorter.get_ready():
            order.append(node)
            sorter.done(node)
    return order, ignored


def test_dependency_graph():
    packages = [package('a', 'b', 'not_scanned', 'a'), package('b'), package('b')]
    assert dependency_graph(packages) == {0: {1, 2}, 1: set(), 2: set()}


def test_cycles_drop_only_their_own_links():
    # 0 <-> 1, 2 -> 3 -> 4 -> 2, and 5 -> 0
    graph = {0: {1}, 1: {0}, 2: {3}, 3: {4}, 4: {2}, 5: {0}}
    order, ignored = static_order(graph)
    assert sorted(order) == list(graph)
    assert len(ignored) == 2
    for dependent, dependencies in graph.items():
        for dependency in dependencies:
            if (dependent, dependency) not in ignored:
                assert order.index(dependency) < order.index(dependent)
    # The graph passed in is not changed.
    assert graph[0] == {1}


# These run in the child processes.

def record(package, log):
    with open(log, 'a') as f:
        f.write(package.name + '\n')
    return 0, 'OK'


def misbehave(package, log):
    if package.name == 'killed':
        os.kill(os.getpid(), signal.SIGKILL)
    if package.name == 'exits':
        os._exit(7)
    if package.name == 'raises':
        raise RuntimeError('unexpected')
    if package.name == 'hangs':
        # A build's own subprocess must be stopped too.
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        with open(log + '.pid', 'w') as f:
            f.write(str(child.pid))
        time.sleep(60)
    return record(package, log)


def test_run_in_order(tmp_path):
    log = str(tmp_path / 'log')
    packages = [package('a', 'b'), package('b', 'c'), package('c'), package('d')]
    results = list(run_in_order(
        packages, dependency_graph(packages), record, log, jobs=4, timeout=60))
    assert sorted(p.name for p, returns, _ in results if returns == 0) == ['a', 'b', 'c', 'd']
    built = (tmp_path / 'log').read_text().split()
    assert built.index('c') < built.index('b') < built.index('a')


def is_running(pid):
    try:
        with open(f'/proc/{pid}/stat') as f:
            return f.read().rsplit(') ', 1)[1][0] != 'Z'
    except OSError:
        return False


def test_lost_processes_release_their_dependents(tmp_path):
    log = str(tmp_path / 'log')
    bad = ['exits', 'hangs', 'killed', 'raises']
    packages = [package(name) for name in bad] + [package('after', *bad)]
    results = {
        p.name: returns for p, returns, _ in run_in_order(
            packages, dependency_graph(packages), misbehave, log, jobs=2, timeout=5)}
    assert results == {'exits': 3, 'hangs': 2, 'killed': 3, 'raises': 3, 'after': 0}
    if os.path.isdir('/proc'):
        pid = int((tmp_path / 'log.pid').read_text())
        for _ in range(50):
            if not is_running(pid):
                break
            time.sleep(0.1)
        assert not is_running(pid)


def test_scan_with_dependency_cycle(tmp_path, capsys):
    """A cycle once left scan waiting for ever."""
    for name, depends in (('cycle_a', 'cycle_b'), ('cycle_b', 'cycle_a')):
        folder = tmp_path / 'src' / name
        folder.mkdir(parents=True)
        (folder / 'package.xml').write_text(
            f'<package format="3"><name>{name}</name><version>0.0.1</version>'
            '<description>d</description><maintainer email="a@example.com">a</maintainer>'
            f'<license>MIT</license><depend>{depends}</depend>'
            '<export><build_type>ament_cmake</build_type></export></package>')
    options = prepare_arguments(argparse.ArgumentParser()).parse_args([
        '-p', str(tmp_path / 'src'), '-c', str(tmp_path / 'xref'),
        '-o', str(tmp_path / 'output'), '-d', str(tmp_path / 'build')])
    main_impl(options)
    assert 'All packages succeeded' in capsys.readouterr().out
