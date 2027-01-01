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

"""
Run one process per package, each after the packages it depends on.

A package's documentation links to its dependencies using the tag files and inventories
that building them writes, so they have to be built first.
"""

from graphlib import CycleError
from graphlib import TopologicalSorter
import heapq
import multiprocessing as mp
from multiprocessing.connection import wait
import os
import signal
import time

# Return codes of a package whose process did not report a result itself.
TIMED_OUT = 2
NO_RESULT = 3


def dependency_graph(packages):
    """
    Return {index: indices of the packages it depends on} for a list of packages.

    Only dependencies between the listed packages count, and of the types whose
    documentation is linked to.
    """
    indices = {}
    for index, package in enumerate(packages):
        indices.setdefault(package.name, []).append(index)

    graph = {}
    for index, package in enumerate(packages):
        dependencies = package.build_depends + package.exec_depends + package.doc_depends
        graph[index] = {
            other
            for dependency in dependencies if dependency.name != package.name
            for other in indices.get(dependency.name, [])
        }
    return graph


def create_sorter(graph):
    """
    Return a prepared TopologicalSorter, and the dependencies it had to ignore.

    One dependency of each cycle is dropped until none are left. The ignored dependencies
    are returned as (dependent, dependency) pairs.
    """
    graph = {node: set(dependencies) for node, dependencies in graph.items()}
    ignored = []
    while True:
        sorter = TopologicalSorter({node: sorted(graph[node]) for node in sorted(graph)})
        try:
            sorter.prepare()
        except CycleError as e:
            # Each node of the reported cycle is a dependency of the node after it.
            dependency, dependent = e.args[1][:2]
            graph[dependent].remove(dependency)
            ignored.append((dependent, dependency))
        else:
            return sorter, ignored


def _kill(process):
    """Kill a package's process, and the builds it started."""
    if not process.is_alive():
        return
    if hasattr(os, 'killpg'):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass  # It has not made its own process group yet.
    process.kill()


def _run_target(target, package, options, connection):
    """Run in the child process."""
    if hasattr(os, 'setsid'):
        # Lead a process group, so that a timeout can kill sphinx-build and doxygen too.
        os.setsid()
    connection.send(target(package, options))
    connection.close()


def run_in_order(packages, graph, target, options, *, jobs, timeout):
    """
    Call target(package, options) in a new process for each package.

    target returns (return code, message). A package starts once those it depends on in
    graph (which must have no cycles) have finished, whether or not they succeeded.

    :returns: an iterator of (package, return code, message), as packages finish
    """
    context = mp.get_context('spawn')
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    dependents = dict.fromkeys(graph, 0)
    for dependencies in graph.values():
        for dependency in dependencies:
            dependents[dependency] += 1

    ready = []  # heap: packages which the most others wait for come first
    running = {}  # index: (process, connection, deadline)
    try:
        while sorter.is_active():
            for index in sorter.get_ready():
                heapq.heappush(ready, (-dependents[index], packages[index].name, index))

            while ready and len(running) < jobs:
                index = heapq.heappop(ready)[-1]
                receiver, sender = context.Pipe(duplex=False)
                process = context.Process(
                    target=_run_target, args=(target, packages[index], options, sender))
                process.start()
                sender.close()
                running[index] = (process, receiver, time.monotonic() + timeout)

            next_deadline = min(deadline for _, _, deadline in running.values())
            wait(
                [connection for _, connection, _ in running.values()],
                timeout=max(0, next_deadline - time.monotonic()))

            for index, (process, connection, deadline) in list(running.items()):
                if connection.poll():
                    try:
                        returns, message = connection.recv()
                    except EOFError:
                        process.join()
                        returns = NO_RESULT
                        message = f'process ended without a result, exit code {process.exitcode}'
                elif time.monotonic() >= deadline:
                    _kill(process)
                    returns = TIMED_OUT
                    message = f'TimeoutError: timed out after {timeout:g} seconds'
                else:
                    continue
                process.join(10)
                _kill(process)  # if it is stuck after sending its result
                connection.close()
                del running[index]
                sorter.done(index)
                yield packages[index], returns, message
    finally:
        for process, _, _ in running.values():
            _kill(process)
