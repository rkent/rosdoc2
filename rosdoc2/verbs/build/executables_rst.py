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
Render the Executables page from the executables of a package scan file.

Each entry of the scan file's ``executables`` list may have (all but ``name`` optional)::

    - name: talker                         # as for ros2 run
      path: lib/demo_nodes_cpp/talker      # installed path, under the install prefix
      run: ros2 run demo_nodes_cpp talker  # null if ros2 run cannot start it
      nodes: [talker.nodl.yaml]            # NoDL documents of the nodes it starts
      description: |-                      # summary, blank line, details
        Publishes ...
      kind: node                           # node, tool, gui, test or other
      example: true                        # a demo, tutorial or example
      usage: ros2 run pkg exe <file>
      arguments: [{name: --rate, description: ..., required: false}]
      requirements: [A connected joystick.]
"""

import re
from typing import Any, Collection, Dict, List, Optional, Sequence

from .nodl.rst import bullet_list, escape, heading, literal, paragraphs
from .package_scan import PackageScan

PAGE_TITLE = 'Executables'
LABEL_PREFIX = 'rosdoc2-executable-'
KIND_TEXT = {
    'node': 'runs ROS nodes',
    'tool': 'command-line tool',
    'gui': 'graphical tool',
    'test': 'test program',
    'other': '',
}
NODL_SUFFIX = re.compile(r'\.nodl\.ya?ml$', re.I)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _ref(label: str, title: str) -> str:
    """Return a :ref: to label shown as title, or the escaped title if a role cannot hold it."""
    if re.fullmatch(r'[\w.+/@-]+', title):
        return f':ref:`{title} <{label}>`'
    return escape(title)


def _node_links(entry: Dict[str, Any], scan: PackageScan, node_pages: Collection[str]
                ) -> List[str]:
    """Links (or names) of the nodes the executable starts."""
    links = []
    nodes = entry.get('nodes') if isinstance(entry.get('nodes'), list) else []
    for spec in nodes:
        if not isinstance(spec, str):
            continue
        docname = NODL_SUFFIX.sub('', spec)
        fqn = ''
        for started in (scan.nodes.get(spec) or {}).get('executables') or []:
            if isinstance(started, dict) and started.get('name') == entry['name']:
                fqn = _text(started.get('node'))
                break
        shown = fqn or docname
        if docname in node_pages and re.fullmatch(r'[\w./-]+', docname) and \
                re.fullmatch(r'[\w./~-]+', shown):
            links.append(f':doc:`{shown} <node_interfaces/{docname}>`')
        else:
            links.append(literal(shown))
    return links


def _arguments(entry: Dict[str, Any]) -> str:
    items = []
    for arg in entry.get('arguments') if isinstance(entry.get('arguments'), list) else []:
        if not isinstance(arg, dict) or not _text(arg.get('name')):
            continue
        line = literal(arg['name'])
        if arg.get('required') is True:
            line += ' (required)'
        description = _text(arg.get('description'))
        if description:
            line += ': ' + escape(description)
        items.append(f'* {line}')
    return '\n'.join(items)


def _nodes_field(links: List[str]) -> str:
    """Return the field naming the nodes an executable implements, linking their pages."""
    return f":{'Node' if len(links) == 1 else 'Nodes'}: {', '.join(links)}"


def _section(entry: Dict[str, Any], title: str, label: str, scan: PackageScan,
             node_pages: Collection[str]) -> str:
    parts = [f'.. _{label}:', heading(title, '-')]
    links = _node_links(entry, scan, node_pages)
    if links:
        # The node pages document the interfaces; link to them before anything else.
        parts.append(_nodes_field(links))
    parts += paragraphs(_text(entry.get('description')))

    fields = []
    run = _text(entry.get('run'))
    if run:
        fields.append(f':Run: {literal(run)}')
    if _text(entry.get('path')):
        fields.append(f":Installed at: {literal(entry['path'])}")
    usage = _text(entry.get('usage'))
    if usage and usage != run:
        fields.append(f':Usage: {literal(usage)}')
    kind = [KIND_TEXT.get(_text(entry.get('kind')), '')]
    if entry.get('example') is True:
        kind.append('example')
    kind = [k for k in kind if k]
    if kind:
        fields.append(f":Kind: {escape(', '.join(kind))}")
    if fields:
        parts.append('\n'.join(fields))

    arguments = _arguments(entry)
    if arguments:
        parts += ['**Arguments**', arguments]
    requirements = [r.strip() for r in entry.get('requirements') or []
                    if isinstance(r, str) and r.strip()] \
        if isinstance(entry.get('requirements'), list) else []
    if requirements:
        parts += ['**Requirements**', bullet_list(requirements)]
    return '\n\n'.join(parts)


def render_executables_page(scan: PackageScan, node_pages: Collection[str] = (),
                            title: str = PAGE_TITLE) -> Optional[str]:
    """
    Return the rst of the Executables page, or None if the scan file lists no executables.

    :param node_pages: docnames (under node_interfaces/) of the node pages that exist, for links.
    """
    entries: Sequence[Dict[str, Any]] = [e for e in scan.executables if _text(e.get('name'))]
    if not entries:
        return None
    counts: Dict[str, int] = {}
    for entry in entries:
        counts[entry['name']] = counts.get(entry['name'], 0) + 1

    described = any(_text(e.get('description')) for e in entries)
    version = f' (version {scan.release_version})' if scan.release_version else ''
    note = f'These executables were found by installing the released package{version}.'
    if described and scan.descriptions_by:
        note += (" Their descriptions were written by a language model from the package's "
                 "source code, and have not been reviewed by the package's maintainers.")
    parts = ['.. GENERATED_CONTENT by rosdoc2.verbs.build.executables_rst.',
             heading(title, '='), '.. note::\n\n   ' + escape(note)]

    overview, sections = [], []
    for i, entry in enumerate(entries):
        name = entry['name'].strip()
        # Two executables of one package can share a name (bin/x and lib/<pkg>/x).
        shown = _text(entry.get('path')) or name if counts[entry['name']] > 1 else name
        label = f'{LABEL_PREFIX}{scan.package}-{i}'
        summary = _text(entry.get('description')).split('\n\n')[0]
        links = _node_links(entry, scan, node_pages)
        line = f'* {_ref(label, shown)}'
        if summary:
            line += f': {escape(summary)}'
        if links:
            line += f" (node {', '.join(links)})"
        overview.append(line)
        sections.append(_section(entry, shown, label, scan, node_pages))
    parts.append('\n'.join(overview))
    parts += sections
    return '\n\n'.join(parts) + '\n'
