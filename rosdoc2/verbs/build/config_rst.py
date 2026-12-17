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
Render the Config Files page from the ``config_files`` list of a package scan file.

Each entry describes one file the package installs under its share folder (all but
``path`` optional)::

    config_files:
    - path: params/nav2_params.yaml        # under share/<package>
      kind: parameters                     # parameters, rviz, rqt perspective, dds profile,
                                           # behavior tree, camera calibration, yaml, json,
                                           # toml, ini, xml, other
      source: params/nav2_params.yaml      # relative to the package folder, or null
      nodes:                               # for parameter files: the nodes it configures
      - {name: amcl, parameter_count: 37, parameters: [alpha1, ...]}
      launch_files: [launch/bringup_launch.py]   # the package's launch files using it

Short text files are shown in full, read from the package's source folder.
"""

import os
import re
from typing import Any, Callable, Collection, Dict, List, Optional

from .launch_rst import launch_docname, NODL_SUFFIX
from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Config Files'
DOCNAME = 'config_files'
SECTIONS = [  # (kinds, section title), in page order
    (('parameters',), 'Parameter Files'),
    (('rviz',), 'RViz Configurations'),
    (('rqt perspective',), 'rqt Perspectives'),
    (('behavior tree',), 'Behavior Trees'),
    (('dds profile',), 'DDS Profiles'),
    (('camera calibration',), 'Camera Calibrations'),
]
OTHER_TITLE = 'Other Configuration Files'
LANGUAGE = {'parameters': 'yaml', 'camera calibration': 'yaml', 'yaml': 'yaml',
            'json': 'json', 'toml': 'toml', 'ini': 'ini', 'xml': 'xml',
            'behavior tree': 'xml', 'dds profile': 'xml'}
MAX_SHOWN_LINES = 150       # longer files are not shown
MAX_SHOWN_BYTES = 12_000
MAX_PAGE_BYTES = 400_000    # contents shown on one page in all
MAX_LISTED_PARAMETERS = 40  # parameter names listed for a node when the file is not shown


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _node_links(scan: PackageScan, node_pages: Collection[str]) -> Dict[str, str]:
    """Map node names (last component and full name) to links to this package's node pages."""
    found: Dict[str, set] = {}
    for spec, entry in scan.nodes.items():
        entry = entry if isinstance(entry, dict) else {}
        docname = NODL_SUFFIX.sub('', spec)
        if docname not in node_pages or not re.fullmatch(r'[\w./-]+', docname):
            continue
        starts = _list(entry.get('executables')) + _list(entry.get('components'))
        fqns = [_text(e.get('node')) for e in starts if isinstance(e, dict)]
        for fqn in filter(None, fqns):
            for key in (fqn, fqn.rstrip('/').rsplit('/', 1)[-1]):
                found.setdefault(key, set()).add((docname, fqn))
    return {key: f':doc:`{fqn} </node_interfaces/{docname}>`'
            for key, pages in found.items() if len(pages) == 1
            for docname, fqn in pages if re.fullmatch(r'[\w./~-]+', fqn)}


def _node_item(node: Dict[str, Any], links: Dict[str, str], listed: bool) -> str:
    name = _text(node.get('name')) or '?'
    link = links.get(name) or links.get(name.lstrip('/')) if not name.startswith('/**') \
        else None
    shown = 'any node that loads it' if name in ('/**', '**') else (link or literal(name))
    count = node.get('parameter_count')
    line = f'* {shown}'
    if isinstance(count, int):
        line += f": {count} parameter{'' if count == 1 else 's'}"
    names = [n for n in _list(node.get('parameters')) if isinstance(n, str) and n]
    if listed and names:
        more = count - MAX_LISTED_PARAMETERS if isinstance(count, int) else 0
        shown_names = ', '.join(literal(n) for n in names[:MAX_LISTED_PARAMETERS])
        line += f' ({shown_names}{f", and {more} more" if more > 0 else ""})'
    return line


def _contents(entry: Dict[str, Any], read: Optional[Callable[[str], Optional[str]]]
              ) -> Optional[str]:
    """Return the file's text if it is short enough to show, else None."""
    if _text(entry.get('kind')) not in LANGUAGE:
        return None
    return short_source(read, _text(entry.get('source')))


def short_source(read: Optional[Callable[[str], Optional[str]]], source: str) -> Optional[str]:
    """Return the text of the source file if it is short enough to show, else None."""
    if not source or read is None:
        return None
    text = read(source)
    if text is None or '\0' in text or len(text.encode()) > MAX_SHOWN_BYTES:
        return None
    text = text.strip('\n')
    if not text or text.count('\n') + 1 > MAX_SHOWN_LINES:
        return None
    return text


def code_block(language: str, text: str) -> str:
    """Return a code-block directive showing text."""
    body = '\n'.join(('   ' + line).rstrip() for line in text.split('\n'))
    return f'.. code-block:: {language}\n   :force:\n\n{body}'


def _file_section(entry: Dict[str, Any], scan: PackageScan, links: Dict[str, str],
                  launch_pages: Dict[str, str], text: Optional[str]) -> str:
    path = _text(entry.get('path'))
    parts = [heading(path, '~'),
             f'Installed as {literal(f"$(find-pkg-share {scan.package})/{path}")}.']
    nodes = [n for n in _list(entry.get('nodes')) if isinstance(n, dict)]
    if nodes:
        items = '\n'.join(_node_item(n, links, text is None) for n in nodes)
        parts.append(f'Sets the parameters of:\n\n{items}')
    users = [u for u in _list(entry.get('launch_files')) if isinstance(u, str)]
    if users:
        items = []
        for u in users:
            if u in launch_pages and re.fullmatch(r'[\w./~@+-]+', u):
                items.append(f':doc:`{u} </{launch_pages[u]}>`')
            else:
                items.append(literal(u))
        parts.append('Used by ' + ', '.join(items) + '.')
    if text is not None:
        parts.append(code_block(LANGUAGE[_text(entry.get('kind'))], text))
    elif not _text(entry.get('source')):
        parts.append('Not found in the package source (it may be generated at build time).')
    return '\n\n'.join(parts)


def source_reader(package_dir: str) -> Callable[[str], Optional[str]]:
    """Return a function reading a short text file under package_dir, or None."""
    root = os.path.realpath(package_dir)

    def read(source: str) -> Optional[str]:
        path = os.path.realpath(os.path.join(root, source))
        if not path.startswith(root + os.sep) or not os.path.isfile(path):
            return None
        try:
            if os.path.getsize(path) > MAX_SHOWN_BYTES:
                return None
            with open(path, encoding='utf-8') as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            return None
    return read


def render_config_page(scan: PackageScan, node_pages: Collection[str] = (),
                       package_dir: str = '') -> Optional[str]:
    """
    Return the rst of the Config Files page, or None if the scan lists no config files.

    :param node_pages: docnames (under node_interfaces/) of the node pages that exist
    :param package_dir: the package's source folder, to show short files from
    """
    entries = [e for e in scan.config_files
               if isinstance(e, dict) and _text(e.get('path'))]
    if not entries:
        return None
    links = _node_links(scan, node_pages)
    launch_pages = {_text(e.get('path')): launch_docname(e) for e in scan.launch_files
                    if isinstance(e, dict) and _text(e.get('path'))}
    read = source_reader(package_dir) if package_dir else None

    groups: List[tuple] = []
    known = set()
    for kinds, title in SECTIONS:
        known.update(kinds)
        groups.append((title, [e for e in entries if _text(e.get('kind')) in kinds]))
    groups.append((OTHER_TITLE, [e for e in entries if _text(e.get('kind')) not in known]))

    version = f' (version {scan.release_version})' if scan.release_version else ''
    note = (f'This list was worked out from the files the released package{version} '
            'installs; contents are shown from the package source.')
    find = literal(f'$(find-pkg-share {scan.package})/<path>')
    params_file = literal(
        f'--ros-args --params-file $(ros2 pkg prefix --share {scan.package})/<path>')
    intro = (f'Files {literal(scan.package)} installs for nodes and tools to read. In a '
             f'launch file, refer to one as {find}; pass a parameter file to a node with '
             f'{params_file}.')
    out = [heading(PAGE_TITLE, '='), '.. note::\n\n   ' + escape(note), intro]
    shown_bytes = 0
    for title, group in groups:
        if not group:
            continue
        out.append(heading(title, '-'))
        for entry in sorted(group, key=lambda e: _text(e.get('path'))):
            text = _contents(entry, read)
            if text is not None:
                if shown_bytes + len(text) > MAX_PAGE_BYTES:
                    text = None
                else:
                    shown_bytes += len(text)
            out.append(_file_section(entry, scan, links, launch_pages, text))
    return '\n\n'.join(out) + '\n'
