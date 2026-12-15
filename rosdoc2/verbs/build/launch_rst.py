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
Render one page per launch file from the launch files of a package scan file.

The package's main page lists the pages (render_launch_overview).

Each entry of the scan file's ``launch_files`` list may have (all but ``name`` optional)::

    - name: navigation_launch.py            # file name
      path: launch/navigation_launch.py     # under the package's share folder
      run: ros2 launch nav2_bringup navigation_launch.py   # null if the name is not unique
      loaded: true                          # false: the file could not be read
      arguments:
      - {name: use_sim_time, default: 'false', description: ..., choices: [...],
         from_include: true}
      nodes:                                # what it starts, as far as plain text shows
      - {package: nav2_controller, executable: controller_server, name: controller_server,
         namespace: ..., conditional: true}
      - {package: composition, plugin: composition::Talker, name: talker,
         container: my_container}
      - {package: controller_manager, executable: spawner, trigger: event}  # or timer
      processes:                            # commands it runs (ExecuteProcess)
      - {command: gz sim -r world.sdf, conditional: true, trigger: timer}
      includes: [nav2_bringup/launch/rviz_launch.py]
      opaque: true                          # an OpaqueFunction hides some actions
      description: |-                       # summary, blank line, details (a language model)
        Starts the Nav2 navigation servers ...
      example: true                         # a demo, tutorial or example
      requirements: [A running Gazebo simulation.]
    # an argument description written by the language model has generated: true
"""

import re
from typing import Any, Collection, Dict, List, Optional

from .nodl.rst import bullet_list, escape, heading, literal, paragraphs
from .package_scan import PackageScan

LAUNCH_DIR = 'launch_files'  # the pages are <LAUNCH_DIR>/<path under share>.rst
NODL_SUFFIX = re.compile(r'\.nodl\.ya?ml$', re.I)
TRIGGER_TEXT = {
    'timer': 'started after a delay',
    'event': 'started when another process starts or exits',
}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def launch_docname(entry: Dict[str, Any]) -> str:
    """Return the docname of a launch file's page: its path under share, made safe."""
    path = _text(entry.get('path')) or _text(entry.get('name'))
    return f"{LAUNCH_DIR}/{re.sub(r'[^A-Za-z0-9_/-]', '_', path)}"


def _doc(docname: str, shown: str) -> str:
    """Return an absolute :doc: link to docname, or the escaped text if a role cannot hold it."""
    if re.fullmatch(r'[\w./~@+-]+', shown):
        return f':doc:`{shown} </{docname}>`'
    return escape(shown)


def _doc_link(docname: str, shown: str, node_pages: Collection[str]) -> Optional[str]:
    if docname in node_pages and re.fullmatch(r'[\w./-]+', docname) and \
            re.fullmatch(r'[\w./~-]+', shown):
        return f':doc:`{shown} </node_interfaces/{docname}>`'
    return None


def _node_page(node: Dict[str, Any], scan: PackageScan,
               node_pages: Collection[str]) -> Optional[str]:
    """Return a link to the page of a node the launch file starts, if documented here."""
    if _text(node.get('package')) != scan.package:
        return None
    name = _text(node.get('name'))
    candidates = []
    for spec, entry in sorted(scan.nodes.items()):
        entry = entry if isinstance(entry, dict) else {}
        if _text(node.get('executable')):
            starts = [_text(e.get('node')) for e in _list(entry.get('executables'))
                      if isinstance(e, dict) and _text(e.get('name')) == node['executable']]
        else:
            plugin = _text(node.get('plugin'))
            starts = [_text(c.get('node')) for c in _list(entry.get('components'))
                      if isinstance(c, dict) and _text(c.get('class')) == plugin]
        for fqn in starts:
            candidates.append((spec, fqn))
    if name:  # a remapped name only matches the node of that name
        candidates = [(s, f) for s, f in candidates if f.rstrip('/').rsplit('/', 1)[-1] == name]
    # Several specs can document one node (one per executable that starts it): any will do.
    if len({f or s for s, f in candidates}) != 1:
        return None
    spec, fqn = candidates[0]
    return _doc_link(NODL_SUFFIX.sub('', spec), fqn or NODL_SUFFIX.sub('', spec), node_pages)


def _node_item(node: Dict[str, Any], scan: PackageScan, node_pages: Collection[str]) -> str:
    package = _text(node.get('package'))
    if _text(node.get('executable')):
        line = literal(f"{package} {node['executable']}".strip())
    else:
        line = literal(_text(node.get('plugin')) or '?')
        if _text(node.get('container')):
            line += f" (component, in container {literal(node['container'])})"
        else:
            line += ' (component)'
    link = _node_page(node, scan, node_pages)
    if link:
        line += f', node {link}'
    elif _text(node.get('name')):
        namespace = _text(node.get('namespace'))
        fqn = node['name'] if not namespace else f"{namespace.rstrip('/')}/{node['name']}"
        line += f', as node {literal(fqn)}'
    return f'* {line}{_marks(node)}'


def _marks(item: Dict[str, Any]) -> str:
    marks = []
    if item.get('conditional') is True:
        marks.append('only under a condition')
    if TRIGGER_TEXT.get(_text(item.get('trigger'))):
        marks.append(TRIGGER_TEXT[item['trigger']])
    return f" ({'; '.join(marks)})" if marks else ''


def _argument_item(arg: Dict[str, Any]) -> str:
    line = literal(arg['name'])
    if isinstance(arg.get('default'), str):
        line += f" (default {literal(arg['default']) if arg['default'] else 'empty'})"
    else:
        line += ' (required)'
    description = _text(arg.get('description'))
    if description:
        line += ': ' + escape(description)
    choices = [str(c) for c in _list(arg.get('choices'))]
    if choices:
        line += ('.' if description and not description.endswith('.') else '') + \
            ' One of ' + ', '.join(literal(c) for c in choices) + '.'
    if arg.get('generated') is True and description:
        line += ' †'
    if arg.get('from_include') is True:
        line += ' *(from an included launch file)*'
    return f'* {line}'


def _include_item(include: str, scan: PackageScan, docnames: Dict[str, str]) -> str:
    prefix = f'{scan.package}/'
    if include.startswith(prefix) and include[len(prefix):] in docnames:
        return f'* {_doc(docnames[include[len(prefix):]], include)}'
    return f'* {literal(include)}'


def _note(entry: Dict[str, Any], scan: PackageScan) -> str:
    version = f' (version {scan.release_version})' if scan.release_version else ''
    note = (f'This launch file was found by installing the released package{version}. Its '
            'arguments, and the nodes it starts, were read by loading the file without '
            'launching it, so nodes that are only decided at launch time are not listed.')
    generated = any(isinstance(a, dict) and a.get('generated') is True
                    for a in _list(entry.get('arguments')))
    if (_text(entry.get('description')) or generated) and scan.descriptions_by:
        note += (" Its description was written by a language model from the package's "
                 "source code, and has not been reviewed by the package's maintainers.")
        if generated:
            note += (' So were the argument descriptions marked †; the others come from the '
                     'launch file.')
    return note


def _page(entry: Dict[str, Any], scan: PackageScan, node_pages: Collection[str],
          docnames: Dict[str, str]) -> str:
    title = _text(entry.get('path')) or entry['name'].strip()
    # The pages are reached from the package's main page, not from a toctree.
    parts = [':orphan:', '.. GENERATED_CONTENT by rosdoc2.verbs.build.launch_rst.',
             heading(title, '='), '.. note::\n\n   ' + escape(_note(entry, scan))]
    parts += paragraphs(_text(entry.get('description')))
    run = _text(entry.get('run'))
    fields = [f':Package: {escape(scan.package)}']
    if run:
        fields.append(f':Run: {literal(run)}')
    if entry.get('example') is True:
        fields.append(':Kind: example')
    parts.append('\n'.join(fields))
    if not run:
        parts.append(f"Another launch file of this package has the name {literal(entry['name'])}, "
                     'so give its full path to ``ros2 launch``.')
    arguments = [a for a in _list(entry.get('arguments'))
                 if isinstance(a, dict) and _text(a.get('name'))]
    if arguments:
        parts += [heading('Arguments', '-'), '\n'.join(_argument_item(a) for a in arguments)]
    elif entry.get('loaded') is True:
        parts.append('It takes no arguments.')
    nodes = [n for n in _list(entry.get('nodes')) if isinstance(n, dict)]
    if nodes:
        parts += [heading('Starts', '-'),
                  '\n'.join(_node_item(n, scan, node_pages) for n in nodes)]
    processes = [p for p in _list(entry.get('processes'))
                 if isinstance(p, dict) and _text(p.get('command'))]
    if processes:
        runs = [f"* {literal(p['command'].strip())}{_marks(p)}" for p in processes]
        parts += [heading('Runs', '-'), '\n'.join(runs)]
    if entry.get('opaque') is True:
        parts.append('Some of its actions are created only when it is launched, so they are '
                     'not listed here.')
    includes = [i.strip() for i in _list(entry.get('includes')) if _text(i)]
    if includes:
        parts += [heading('Includes', '-'),
                  '\n'.join(_include_item(i, scan, docnames) for i in includes)]
    requirements = [r.strip() for r in _list(entry.get('requirements'))
                    if isinstance(r, str) and r.strip()]
    if requirements:
        parts += [heading('Requirements', '-'), bullet_list(requirements)]
    return '\n\n'.join(parts) + '\n'


def _entries(scan: PackageScan) -> List[Dict[str, Any]]:
    return [e for e in scan.launch_files if _text(e.get('name'))]


def render_launch_overview(scan: PackageScan) -> Optional[str]:
    """
    Return the list of launch files for the package's main page, or None if there are none.

    Each item links to the launch file's page and gives its summary.
    """
    lines = []
    for entry in _entries(scan):
        shown = _text(entry.get('path')) or entry['name'].strip()
        summary = _text(entry.get('description')).split('\n\n')[0]
        lines.append(f'* {_doc(launch_docname(entry), shown)}'
                     + (f': {escape(summary)}' if summary else ''))
    return '\n'.join(lines) if lines else None


def render_launch_pages(scan: PackageScan, node_pages: Collection[str] = ()) -> Dict[str, str]:
    """
    Return the rst of one page per launch file, by docname (under launch_files/).

    :param node_pages: docnames (under node_interfaces/) of the node pages that exist, for links
        from the nodes a launch file starts.
    """
    entries = _entries(scan)
    docnames = {_text(e.get('path')) or e['name']: launch_docname(e) for e in entries}
    return {launch_docname(e): _page(e, scan, node_pages, docnames) for e in entries}
