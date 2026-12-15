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

"""
Presentation-neutral summaries of a NoDL document.

Adapted from nodl_docgen.summarize (https://github.com/ros-tooling/nodl, commit 7417fec),
split out so that the rows can be rendered and tested without nodl_schema installed.
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class ParameterRow:
    """
    One declared ROS parameter.

    ``default`` is empty when the document declares no default, which makes the parameter
    required at startup. ``read_only`` is ``'yes'`` or empty, so it can be used as a cell as-is.
    """

    name: str
    type: str  # noqa: A003
    default: str = ''
    description: str = ''
    read_only: str = ''
    constraints: Tuple[str, ...] = ()
    additional_constraints: str = ''


@dataclass(frozen=True)
class EndpointRow:
    """
    One topic or service endpoint.

    ``qos`` is empty when the profile is absent or entirely system default.
    """

    name: str
    type: str  # noqa: A003
    qos: str = ''
    description: str = ''


@dataclass(frozen=True)
class ActionRow:
    """One action endpoint. Actions carry no QoS profile in NoDL."""

    name: str
    type: str  # noqa: A003
    description: str = ''


@dataclass(frozen=True)
class ExecutableRow:
    """
    One executable that starts the node.

    ``node`` is the fully qualified name of the node it starts with default arguments, or empty
    if unknown. ``package`` is the package of the executable, or empty for the package that
    holds the NoDL document.
    """

    name: str
    node: str = ''
    package: str = ''


@dataclass(frozen=True)
class ComponentRow:
    """
    One component class that creates the node when loaded into a component container.

    ``node`` is the fully qualified name of the node it creates with default arguments, or
    empty if unknown.
    """

    cls: str
    node: str = ''


@dataclass(frozen=True)
class NodeSummary:
    """
    Everything a renderer needs to draw one node's interface.

    ``includes`` holds the direct include refs, unresolved, for a "composed from" note.
    ``executables`` lists the executables that start the node. NoDL has no field for them yet,
    so they come from the package's executables.yaml (see the nodl.executables module).
    ``components`` lists the component classes that create the node, from the package scan
    file. Every other field is a table whose rows are in document order.
    """

    description: str = ''
    includes: Tuple[str, ...] = ()
    executables: Tuple[ExecutableRow, ...] = ()
    components: Tuple[ComponentRow, ...] = ()
    parameters: Tuple[ParameterRow, ...] = ()
    publishers: Tuple[EndpointRow, ...] = ()
    subscriptions: Tuple[EndpointRow, ...] = ()
    service_servers: Tuple[EndpointRow, ...] = ()
    service_clients: Tuple[EndpointRow, ...] = ()
    action_servers: Tuple[ActionRow, ...] = ()
    action_clients: Tuple[ActionRow, ...] = ()
