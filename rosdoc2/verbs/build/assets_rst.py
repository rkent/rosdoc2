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
Render the Assets page from the ``assets`` block of a package scan file.

The block (all keys optional)::

    assets:
      robot_models:
      - path: urdf/robot.urdf.xacro        # under share/<package>
        format: xacro                      # or urdf
        top_level: true                    # a model to load, not a file of macros
        robot: my_robot
        arguments: [{name: prefix, default: ''}]
        macros: [{name: arm, params: [prefix, '*origin']}]
        includes: [other_pkg/urdf/arm.xacro]
        links: [base_link]                 # as written (when not expanded)
        joints: [{name: j1, type: fixed, parent: base_link, child: tool0}]
        expanded:                          # xacro with the default arguments
          {robot, root, link_count, joint_count, links, joints}
        expand_error: Undefined substitution argument name
        launch_files: [launch/view.launch.py]
      semantic_models: [{path, robot, groups, end_effectors: [{name, group, parent_link}],
                         launch_files}]
      worlds: [{path, names, launch_files}]
      sim_models: [{path, name, description}]
      maps: [{path, image, resolution, origin, launch_files}]
      files: {count, by_extension: {stl: 12}, folders: [meshes/]}
"""

import re
from typing import Any, Callable, Dict, List, Optional

from .config_rst import code_block, MAX_PAGE_BYTES, short_source, source_reader
from .launch_rst import launch_docname
from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Assets'
DOCNAME = 'assets'
MAX_TREE_LINKS = 120  # larger models list their links instead of a tree
SAFE_SHELL = re.compile(r'[\w./:=@+-]*')


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _dicts(value: Any) -> List[Dict[str, Any]]:
    return [v for v in _list(value) if isinstance(v, dict)]


def _names(value: Any) -> List[str]:
    return [v for v in _list(value) if isinstance(v, str) and v]


def _launch_links(entry: Dict[str, Any], launch_pages: Dict[str, str]) -> Optional[str]:
    users = _names(entry.get('launch_files'))
    if not users:
        return None
    items = []
    for u in users:
        if u in launch_pages and re.fullmatch(r'[\w./~@+-]+', u):
            items.append(f':doc:`{u} </{launch_pages[u]}>`')
        else:
            items.append(literal(u))
    return 'Used by ' + ', '.join(items) + '.'


def _installed(scan: PackageScan, path: str) -> str:
    return f'Installed as {literal(f"$(find-pkg-share {scan.package})/{path}")}.'


def _tree(links: List[str], joints: List[Dict[str, Any]], root: str) -> str:
    """Return the link tree as a nested rst bullet list."""
    children: Dict[str, List[Dict[str, Any]]] = {}
    for j in joints:
        if _text(j.get('parent')) and _text(j.get('child')):
            children.setdefault(j['parent'], []).append(j)
    lines: List[str] = []
    seen = set()

    def walk(link: str, depth: int, joint: Optional[Dict[str, Any]]) -> None:
        if link in seen:
            return
        seen.add(link)
        pad = '  ' * depth
        line = f'{pad}* {literal(link)}'
        if joint is not None:
            kind = _text(joint.get('type'))
            line += f" (joint {literal(_text(joint.get('name')) or '?')}" + \
                (f', {escape(kind)})' if kind else ')')
        lines.extend([line, ''])
        for j in children.get(link, []):
            walk(j['child'], depth + 1, j)

    walk(root, 0, None)
    for link in links:  # links not reached from the root
        if link not in seen:
            walk(link, 0, None)
    return '\n'.join(lines).rstrip()


def _robot_model(entry: Dict[str, Any], scan: PackageScan,
                 launch_pages: Dict[str, str], text: Optional[str] = None) -> str:
    """Return the section of a top-level robot model; text is its source, if shown."""
    path = _text(entry.get('path'))
    parts = [heading(path, '~'), _installed(scan, path)]
    used = _launch_links(entry, launch_pages)
    if used:
        parts.append(used)
    args = [a for a in _dicts(entry.get('arguments')) if _text(a.get('name'))]
    if text is not None:
        parts.append(code_block('xml', text))
    elif args:
        items = []
        for a in args:
            item = f"* {literal(a['name'])}"
            if isinstance(a.get('default'), str):
                default = a['default']
                item += f' (default {literal(default)})' if default.strip() else \
                    ' (default empty)'
            items.append(item)
        parts.append('xacro arguments:\n\n' + '\n'.join(items))
    share = f'$(ros2 pkg prefix --share {scan.package})/{path}'
    if SAFE_SHELL.fullmatch(scan.package) and SAFE_SHELL.fullmatch(path):
        load = f'xacro {share}' if _text(entry.get('format')) == 'xacro' else f'cat {share}'
        parts.append('To publish it, give it to ``robot_state_publisher``:\n\n'
                     '.. code-block:: bash\n\n'
                     '   ros2 run robot_state_publisher robot_state_publisher \\\n'
                     f'     --ros-args -p robot_description:="$({load})"')
    expanded = entry.get('expanded') if isinstance(entry.get('expanded'), dict) else None
    if expanded:
        links = _names(expanded.get('links'))
        joints = _dicts(expanded.get('joints'))
        count = expanded.get('link_count', len(links))
        jcount = expanded.get('joint_count', len(joints))
        root = _text(expanded.get('root'))
        robot = _text(expanded.get('robot'))
        text = 'With its default arguments, the model'
        if robot:
            text += f' (robot {literal(robot)})'
        if not count:
            text += ' defines no links.'
        else:
            text += f' has {count} link{"" if count == 1 else "s"} and {jcount} ' \
                f'joint{"" if jcount == 1 else "s"}'
            text += f'; the root link is {literal(root)}.' if root else '.'
        parts.append(text)
        if root and links and count <= MAX_TREE_LINKS and len(links) == count:
            parts.append(_tree(links, joints, root))
        elif links:
            more = count - len(links) if isinstance(count, int) else 0
            listed = ', '.join(literal(n) for n in links)
            parts.append(f'Links: {listed}' + (f', and {more} more.' if more > 0 else '.'))
    elif _text(entry.get('expand_error')):
        parts.append('It could not be expanded with its default arguments (xacro: '
                     f"{escape(entry['expand_error'])}), so its links are not listed.")
    elif text is None:
        links = _names(entry.get('links'))
        if links:
            parts.append('Links written in the file: ' + ', '.join(literal(n) for n in links)
                         + '.')
    return '\n\n'.join(parts)


def _macro_file(entry: Dict[str, Any], scan: PackageScan, text: Optional[str] = None) -> str:
    """Return the section of a file of xacro macros; text is its source, if shown."""
    path = _text(entry.get('path'))
    parts = [heading(path, '~')]
    include = f'<xacro:include filename="$(find {scan.package})/{path}"/>'
    if SAFE_SHELL.fullmatch(scan.package) and SAFE_SHELL.fullmatch(path):
        parts.append(f'.. code-block:: xml\n\n   {include}')
    else:
        parts.append(_installed(scan, path))
    items = []
    for m in _dicts(entry.get('macros')):
        if not _text(m.get('name')):
            continue
        params = ' '.join(_names(m.get('params')))
        items.append(f"* {literal(m['name'])}" + (f': {literal(params)}' if params else ''))
    if text is not None:
        parts.append(code_block('xml', text))
    elif items:
        parts.append('Macros and their parameters:\n\n' + '\n'.join(items))
    return '\n\n'.join(parts)


def _semantic(entry: Dict[str, Any], scan: PackageScan,
              launch_pages: Dict[str, str]) -> str:
    path = _text(entry.get('path'))
    parts = [heading(path, '~'), _installed(scan, path)]
    if _text(entry.get('robot')):
        parts.append(f"Robot {literal(entry['robot'])}.")
    groups = _names(entry.get('groups'))
    if groups:
        parts.append('Planning groups: ' + ', '.join(literal(g) for g in groups) + '.')
    effectors = []
    for e in _dicts(entry.get('end_effectors')):
        if _text(e.get('name')):
            text = f"* {literal(e['name'])}"
            details = [f"group {literal(e['group'])}" if _text(e.get('group')) else '',
                       f"on link {literal(e['parent_link'])}" if _text(e.get('parent_link'))
                       else '']
            details = [d for d in details if d]
            effectors.append(text + (f" ({', '.join(details)})" if details else ''))
    if effectors:
        parts.append('End effectors:\n\n' + '\n'.join(effectors))
    used = _launch_links(entry, launch_pages)
    if used:
        parts.append(used)
    return '\n\n'.join(parts)


def _simple_list(entries: List[Dict[str, Any]], scan: PackageScan,
                 launch_pages: Dict[str, str], describe) -> str:
    items = []
    for e in entries:
        path = _text(e.get('path'))
        line = f'* {literal(path)}'
        extra = describe(e)
        if extra:
            line += f': {extra}'
        used = _launch_links(e, launch_pages)
        if used:
            line += f' {used}'
        items.append(line)
    return '\n'.join(items)


def _world(e: Dict[str, Any]) -> str:
    names = _names(e.get('names'))
    return ('world ' + ', '.join(literal(n) for n in names) + '.') if names else ''


def _sim_model(e: Dict[str, Any]) -> str:
    text = literal(_text(e.get('name'))) if _text(e.get('name')) else ''
    if _text(e.get('description')):
        text += (', ' if text else '') + escape(e['description'])
    return text


def _map(e: Dict[str, Any]) -> str:
    details = []
    if isinstance(e.get('resolution'), (int, float)):
        details.append(f"{e['resolution']} m per cell")
    origin = _list(e.get('origin'))
    if origin and all(isinstance(v, (int, float)) for v in origin):
        details.append(f'origin {literal(str(origin))}')
    if _text(e.get('image')):
        details.append(f"image {literal(e['image'])}")
    return ', '.join(details) + ('.' if details else '')


def _sources(read: Optional[Callable[[str], Optional[str]]]
             ) -> Callable[[Dict[str, Any]], Optional[str]]:
    """Return a function giving an entry's source text to show, within the page budget."""
    shown = [0]

    def source(entry: Dict[str, Any]) -> Optional[str]:
        text = short_source(read, _text(entry.get('source')))
        if text is None or shown[0] + len(text) > MAX_PAGE_BYTES:
            return None
        shown[0] += len(text)
        return text
    return source


def render_assets_page(scan: PackageScan, package_dir: str = '') -> Optional[str]:
    """
    Return the rst of the Assets page, or None if the scan lists no assets.

    :param package_dir: the package's source folder, to show short robot model files from
    """
    block = scan.assets
    models = [m for m in _dicts(block.get('robot_models')) if _text(m.get('path'))]
    top = [m for m in models if m.get('top_level')]
    macro_files = [m for m in models if not m.get('top_level') and _dicts(m.get('macros'))]
    semantic = [m for m in _dicts(block.get('semantic_models')) if _text(m.get('path'))]
    worlds = [m for m in _dicts(block.get('worlds')) if _text(m.get('path'))]
    sims = [m for m in _dicts(block.get('sim_models')) if _text(m.get('path'))]
    maps = [m for m in _dicts(block.get('maps')) if _text(m.get('path'))]
    files = block.get('files') if isinstance(block.get('files'), dict) else {}
    others = [m for m in models if not m.get('top_level') and not _dicts(m.get('macros'))]
    if not (top or macro_files or semantic or worlds or sims or maps or files or others):
        return None
    launch_pages = {_text(e.get('path')): launch_docname(e) for e in scan.launch_files
                    if isinstance(e, dict) and _text(e.get('path'))}
    source = _sources(source_reader(package_dir) if package_dir else None)

    version = f' (version {scan.release_version})' if scan.release_version else ''
    note = (f'This was worked out from the files the released package{version} installs, '
            'read from the package source; robot models were expanded with xacro using '
            'their default arguments. Short model files are shown from the package source.')
    out = [heading(PAGE_TITLE, '='), '.. note::\n\n   ' + escape(note)]
    if top:
        out.append(heading('Robot Models', '-'))
        out.extend(_robot_model(m, scan, launch_pages, source(m)) for m in top)
    if macro_files:
        out.append(heading('xacro Macro Files', '-'))
        out.append('Files of macros for building robot models; include one in a model with '
                   'its line shown.')
        out.extend(_macro_file(m, scan, source(m)) for m in macro_files)
    if others:
        out.append(heading('Other Robot Description Files', '-'))
        out.append(_simple_list(others, scan, launch_pages, lambda e: ''))
    if semantic:
        out.append(heading('MoveIt Semantic Models', '-'))
        out.extend(_semantic(m, scan, launch_pages) for m in semantic)
    if worlds:
        out.append(heading('Simulation Worlds', '-'))
        out.append(_simple_list(worlds, scan, launch_pages, _world))
    if sims:
        out.append(heading('Simulation Models', '-'))
        out.append(_simple_list(sims, scan, launch_pages, _sim_model))
    if maps:
        out.append(heading('Maps', '-'))
        out.append(_simple_list(maps, scan, launch_pages, _map))
    count = files.get('count')
    if isinstance(count, int) and count > 0:
        by_ext = files.get('by_extension') if isinstance(files.get('by_extension'), dict) \
            else {}
        kinds = ', '.join(f'{n} {literal(str(ext))}' for ext, n in by_ext.items()
                          if isinstance(n, int))
        folders = ', '.join(literal(f) for f in _names(files.get('folders')))
        text = f'{count} more file{"" if count == 1 else "s"} (meshes, textures and other ' \
            'data)'
        text += f': {kinds}' if kinds else ''
        text += f', in {folders}.' if folders else '.'
        out.extend([heading('Meshes and Other Files', '-'), text])
    return '\n\n'.join(out) + '\n'
