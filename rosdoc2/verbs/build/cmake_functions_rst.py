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
Render the CMake Functions page from the ``cmake_functions`` list of a package scan file.

Each entry is a function or macro the package installs (all but ``name`` optional)::

    cmake_functions:
    - name: rclcpp_components_register_node
      kind: function                    # or macro
      file: share/rclcpp_components/cmake/rclcpp_components_register_node.cmake
      find_package: rclcpp_components   # the package config that loads it, or null
      params: [target]                  # positional parameters
      options: [NO_UNDEFINED_SYMBOLS]   # cmake_parse_arguments keywords; '?' if unknown
      one_value: [PLUGIN, EXECUTABLE]
      multi_value: []
      description: ...                  # the comment above the definition
      public: true                      # marked @public (ament)
      internal: true                    # name starts with _, or has __

Comments in ament's style (``:param x: ...`` and ``:type x: ...`` lines) become a
parameter list.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'CMake Functions'
DOCNAME = 'cmake_functions'
SAFE = re.compile(r'[A-Za-z0-9_.+-]+')
FIELD = re.compile(r'^:(param|type|returns?|rtype)\s*([^:]*):\s*(.*)$')


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _names(value: Any) -> List[str]:
    return [v for v in value if isinstance(v, str) and SAFE.fullmatch(v)] \
        if isinstance(value, list) else []


def usage(fn: Dict[str, Any]) -> str:
    """Return a usage line for a function: name(<param> [OPTION] [KEY <value>] ...)."""
    parts = []
    for p in _names(fn.get('params')):
        parts.append(f'<{p}>')
    parts += [f'[{o}]' for o in _names(fn.get('options'))]
    parts += [f'[{k} <value>]' for k in _names(fn.get('one_value'))]
    parts += [f'[{k} <values>...]' for k in _names(fn.get('multi_value'))]
    if any(fn.get(k) == '?' for k in ('options', 'one_value', 'multi_value')):
        parts.append('...')
    line = f"{fn['name']}({' '.join(parts)})"
    if len(line) <= 90:
        return line
    return f"{fn['name']}(\n" + ''.join(f'  {p}\n' for p in parts) + ')'


def _description(text: str) -> List[str]:
    """Split an ament-style comment into escaped paragraphs and a parameter list."""
    paragraphs: List[str] = []
    fields: List[Tuple[str, str, str]] = []  # (kind, name, text)
    current: List[str] = []
    for line in text.split('\n'):
        stripped = line.strip()
        m = FIELD.match(stripped)
        if m:
            if current:
                paragraphs.append(' '.join(current))
                current = []
            fields.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
        elif fields and stripped and line[:1].isspace():  # a field's continuation
            kind, name, value = fields[-1]
            fields[-1] = (kind, name, f'{value} {stripped}')
        elif not stripped:
            if current:
                paragraphs.append(' '.join(current))
                current = []
        else:
            current.append(stripped)
    if current:
        paragraphs.append(' '.join(current))
    out = [escape(p) for p in paragraphs if p.strip()]
    types = {name: value for kind, name, value in fields if kind == 'type'}
    items = []
    for kind, name, value in fields:
        if kind == 'param' and name:
            item = f'* {literal(name)}'
            if types.get(name):
                item += f' ({escape(types[name])})'
            if value:
                item += f': {escape(value)}'
            items.append(item)
        elif kind in ('return', 'returns') and value:
            items.append(f'* returns: {escape(value)}')
    if items:
        out.append('\n'.join(items))
    return out


def _function(fn: Dict[str, Any]) -> str:
    code = '\n'.join('   ' + line for line in usage(fn).split('\n'))
    parts = [heading(fn['name'], '~'), f'.. code-block:: cmake\n\n{code}']
    kind = 'Macro' if _text(fn.get('kind')) == 'macro' else 'Function'
    where = f'{kind}, defined in {literal(_text(fn.get("file")))}.' if _text(fn.get('file')) \
        else f'{kind}.'
    parts.append(where)
    if _text(fn.get('description')):
        parts.extend(_description(fn['description']))
    return '\n\n'.join(parts)


def render_cmake_functions_page(scan: PackageScan) -> Optional[str]:
    """Return the rst of the CMake Functions page, or None if the scan lists none."""
    fns = [f for f in scan.cmake_functions
           if isinstance(f, dict) and SAFE.fullmatch(_text(f.get('name')))]
    if not fns:
        return None
    public = [f for f in fns if not f.get('internal')]
    internal = [f for f in fns if f.get('internal')]
    loaded = [f for f in public if _text(f.get('find_package'))]
    unloaded = [f for f in public if not _text(f.get('find_package'))]
    configs = list(dict.fromkeys(_text(f['find_package']) for f in loaded))

    version = f' (version {scan.release_version})' if scan.release_version else ''
    out = [heading(PAGE_TITLE, '='),
           '.. note::\n\n   ' + escape(
               f'This was read from the CMake files the released package{version} '
               'installs: the signatures from each definition and its '
               'cmake_parse_arguments call, the text from the comment above it.')]
    for config in configs:
        group = [f for f in loaded if f['find_package'] == config]
        if len(configs) > 1 or unloaded:
            out.append(heading(f'From find_package({config})', '-'))
        if SAFE.fullmatch(config):
            out.append(f'In a ``CMakeLists.txt``, these become available after:\n\n'
                       f'.. code-block:: cmake\n\n   find_package({config} REQUIRED)')
        out.extend(_function(f) for f in group)
    if unloaded:
        out.append(heading('Other Functions', '-'))
        out.append('These are installed in files that the package config does not include; '
                   'another CMake file must include their file first.')
        out.extend(_function(f) for f in unloaded)
    if internal:
        out.append(heading('Internal Functions', '-'))
        out.append('Helpers for the functions above, by their names not meant to be called '
                   'directly: ' + ', '.join(literal(f['name']) for f in internal) + '.')
    return '\n\n'.join(out) + '\n'
