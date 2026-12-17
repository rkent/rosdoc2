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
Render the Library Usage page from the ``library`` block of a package scan file.

The block says how another package uses this one as a library (all keys optional)::

    library:
      cmake:
        find_package: [tf2_ros]              # names of the installed CMake package configs
        config: tf2_ros                      # the one to find_package
        targets:                             # imported targets
        - name: tf2_ros::tf2_ros
          type: SHARED                       # SHARED, STATIC, INTERFACE, ...
          main: true                         # shown in the target_link_libraries example
          library: lib/libtf2_ros.so
          loaded_at_run_time: true           # a plugin or component library
        ament_target_dependencies: true      # exports libraries but no targets
      headers:
        include_dirs: [include/tf2_ros]      # under the install prefix
        count: 16
        files: [tf2_ros/buffer.hpp, ...]     # as written in #include
      python:
        modules: [tf2_ros]
      pkg_config: [ompl]                     # pkg-config module names
"""

import os
import re
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ElementTree

from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Library Usage'
DOCNAME = 'library'
# Names that can go into a code block as they are.
SAFE_NAME = re.compile(r'[\w:.+@/-]+')
MAX_LISTED_HEADERS = 60
# Folder of Exhale's generated C++ API pages (exhale_args containmentFolder).
EXHALE_FOLDER = 'generated'


def exhale_file_pages(doxygen_xml_directory: str) -> Dict[str, str]:
    """
    Return {file location: docname of Exhale's page for it} for the files Doxygen read.

    The location is the path Doxygen records, relative to its STRIP_FROM_PATH (the
    package folder for rosdoc2's default Doxyfile), e.g.
    include/camera_info_manager/camera_info_manager.hpp; Exhale names the page after it
    (exhale.graph.ExhaleRoot.initializeNodeFilenameAndLink).
    """
    pages = {}
    try:
        index = ElementTree.parse(os.path.join(doxygen_xml_directory, 'index.xml'))
    except (OSError, ElementTree.ParseError):
        return pages
    for compound in index.getroot().iter('compound'):
        if compound.get('kind') != 'file':
            continue
        path = os.path.join(doxygen_xml_directory, compound.get('refid', '') + '.xml')
        try:
            location = ElementTree.parse(path).getroot().find('compounddef/location')
        except (OSError, ElementTree.ParseError):
            continue
        name = location.get('file') if location is not None else None
        if name:
            unique = name.replace(':', '_').replace(os.sep, '_').replace(' ', '_')
            pages[name] = f'{EXHALE_FOLDER}/file_{unique}'
    return pages


def header_pages(headers: List[str], file_pages: Dict[str, str]) -> Dict[str, str]:
    """
    Return {header: docname} for the headers (paths as #include'd) that have a file page.

    A header matches the file location that ends with it, the shortest if several do.
    """
    out = {}
    for header in headers:
        matches = [loc for loc in file_pages
                   if loc == header or loc.endswith('/' + header)]
        if matches:
            out[header] = file_pages[min(matches, key=len)]
    return out


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _names(value: Any) -> List[str]:
    return [v for v in _list(value) if isinstance(v, str) and SAFE_NAME.fullmatch(v)]


def _code(language: str, lines: List[str]) -> str:
    return f'.. code-block:: {language}\n\n' + '\n'.join('   ' + line for line in lines)


def _targets(cmake: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [t for t in _list(cmake.get('targets'))
            if isinstance(t, dict) and isinstance(t.get('name'), str)
            and SAFE_NAME.fullmatch(t['name'])]


def _other_configs(package: str, config: str, others: List[str],
                   kinds: Dict[str, Any]) -> str:
    """Return rst saying what the configs other than the one to find are for."""
    kinds = kinds if isinstance(kinds, dict) else {}

    def kind(name):
        k = kinds.get(name)
        return k if isinstance(k, dict) and isinstance(k.get('kind'), str) else {}
    items = []
    components: Dict[str, List[str]] = {}
    for name in others:
        k = kind(name)
        of = k.get('of') if isinstance(k.get('of'), str) else ''
        if k.get('kind') == 'component' and of and isinstance(k.get('component'), str):
            components.setdefault(of, []).append(k['component'])
    for of, parts in components.items():
        example = literal(f'find_package({of} COMPONENTS {parts[0]})')
        configs = ', '.join(literal(f'{of}-{p}') for p in parts)
        if len(parts) == 1:
            items.append(f'* Component of {literal(of)}: {literal(parts[0])} (configuration '
                         f'{configs}). Load it with {example}.')
        else:
            items.append(f'* Components of {literal(of)}: '
                         + ', '.join(literal(p) for p in parts)
                         + f' (configurations {configs}). Load one with {example}.')
    plain = []
    for name in others:
        k = kind(name)
        of = k.get('of') if isinstance(k.get('of'), str) else ''
        if k.get('kind') == 'component' and of and isinstance(k.get('component'), str):
            continue
        if k.get('kind') == 'all' and of:
            items.append(f'* {literal(name)}: {literal(of)} with all its components.')
        elif k.get('kind') == 'alias' and of:
            items.append(f'* {literal(name)}: an alias with no targets of its own; it finds '
                         f'{literal(of)}.')
        elif k.get('kind') == 'ament':
            text = f"* {literal(name)}: the package's own ament configuration"
            if config:
                text += f"; {literal(config)} is the one with the library's targets"
            items.append(text + '.')
        else:
            plain.append(name)
    if plain and not items:
        return ('It also installs the CMake package configurations '
                + ', '.join(literal(n) for n in plain) + '.')
    if plain:
        items.append('* Other configurations: ' + ', '.join(literal(n) for n in plain) + '.')
    return 'Other CMake package configurations it installs:\n\n' + '\n'.join(items)


def _cmake_section(package: str, cmake: Dict[str, Any], pkg_config: List[str]) -> List[str]:
    names = _names(cmake.get('find_package'))
    targets = _targets(cmake)
    if not names and not targets and not pkg_config:
        return []
    parts = [heading('CMake', '-')]
    # Plain CMake projects may name their config after the project, not the ROS package.
    config = cmake.get('config')
    if not (isinstance(config, str) and config in names):
        config = package if package in names else ''
    lines = [f'find_package({config} REQUIRED)'] if config else []
    linked = [t['name'] for t in targets if t.get('main')]
    if linked:
        lines.append(f'target_link_libraries(my_target PUBLIC {" ".join(linked)})')
    elif cmake.get('ament_target_dependencies') and config:
        lines.append(f'ament_target_dependencies(my_target {package})')
    if lines:
        parts.append(_code('cmake', lines))
    others = [n for n in names if n != config]
    if others and config:
        parts.append(_other_configs(package, config, others, cmake.get('config_kinds')))
    elif others:
        parts.append('It installs the CMake package configurations '
                     + ', '.join(literal(n) for n in others) + '.')
    if cmake.get('ament_target_dependencies') and not linked:
        parts.append('The package exports libraries or include directories, but no CMake '
                     f'targets, so {literal("ament_target_dependencies")} adds them.')
    if len(targets) > len(linked):
        parts.append('Exported targets:')
        items = []
        for t in targets:
            item = f'* {literal(t["name"])}'
            notes = []
            if isinstance(t.get('type'), str) and t['type'] != 'UNKNOWN':
                notes.append(t['type'].lower())
            if t.get('loaded_at_run_time'):
                notes.append('a plugin or component library, loaded at run time')
            if notes:
                item += f' ({escape(", ".join(notes))})'
            items.append(item)
        parts.append('\n'.join(items))
    if pkg_config:
        parts.append('Without CMake, pkg-config finds it as '
                     + ', '.join(literal(n) for n in pkg_config) + '.')
    return parts


def _example_header(package: str, files: List[str]) -> str:
    for candidate in (f'{package}/{package}.hpp', f'{package}/{package}.h'):
        if candidate in files:
            return candidate
    top = [f for f in files if f.count('/') == 1 and f.startswith(package + '/')]
    return (top or [f for f in files if f.count('/') == 1] or files)[0]


def _header_item(header: str, pages: Dict[str, str]) -> str:
    if header in pages and SAFE_NAME.fullmatch(header):
        return f'* :doc:`{header} <{pages[header]}>`'
    return f'* {literal(header)}'


def _headers_section(package: str, headers: Dict[str, Any], cpp_api: str,
                     pages: Dict[str, str]) -> List[str]:
    files = _names(headers.get('files'))
    if not files:
        return []
    parts = [heading('Headers', '-')]
    parts.append(_code('cpp', [f'#include "{_example_header(package, files)}"']))
    dirs = _names(headers.get('include_dirs'))
    count = headers.get('count') if isinstance(headers.get('count'), int) else len(files)
    text = (f'{count} header{"s" if count != 1 else ""}')
    if dirs:
        text += ', in ' + ', '.join(literal(d) for d in dirs) + ' under the install prefix'
    if cpp_api:
        text += f'. See also the :doc:`C++ API <{cpp_api}>`'
    parts.append(text + '.')
    shown = files
    if len(files) > MAX_LISTED_HEADERS:
        shown = [f for f in files if f.count('/') <= 1][:MAX_LISTED_HEADERS]
    parts.append('\n'.join(_header_item(f, pages) for f in shown))
    if len(shown) < count:
        parts.append(f'… and {count - len(shown)} more in subfolders.' if shown
                     else f'{count} headers in all.')
    return parts


def _python_section(python: Dict[str, Any], python_api: str) -> List[str]:
    modules = _names(python.get('modules'))
    if not modules:
        return []
    parts = [heading('Python', '-'), _code('python', [f'import {m}' for m in modules])]
    if python_api:
        parts.append(f'See also the :doc:`Python API <{python_api}>`.')
    return parts


def render_library_page(scan: PackageScan, cpp_api: str = '', python_api: str = '',
                        title: str = PAGE_TITLE,
                        file_pages: Optional[Dict[str, str]] = None) -> Optional[str]:
    """
    Return the rst of the Library Usage page, or None if the scan file has no library block.

    :param cpp_api: docname of the package's C++ API page, if there is one, to link to.
    :param python_api: docname of the package's Python API page, if there is one.
    :param file_pages: {file location: docname} of the C++ API's file pages
        (exhale_file_pages), to link the headers listed to.
    """
    library = scan.library
    if not library:
        return None
    package = scan.package
    cmake = library.get('cmake') if isinstance(library.get('cmake'), dict) else {}
    headers = library.get('headers') if isinstance(library.get('headers'), dict) else {}
    python = library.get('python') if isinstance(library.get('python'), dict) else {}
    pkg_config = _names(library.get('pkg_config'))
    sections = (_cmake_section(package, cmake, pkg_config)
                + _headers_section(package, headers, cpp_api,
                                   header_pages(_names(headers.get('files')), file_pages or {}))
                + _python_section(python, python_api))
    if not sections:
        return None
    version = f' (version {scan.release_version})' if scan.release_version else ''
    kinds = [kind for kind, present in (
        ('its CMake package configuration', bool(cmake or pkg_config)),
        ('headers', bool(headers)), ('Python modules', bool(python))) if present]
    listed = kinds[0] if len(kinds) == 1 else ', '.join(kinds[:-1]) + ' and ' + kinds[-1]
    note = f'This was worked out from the files the released package{version} installs: ' \
        f'{listed}.'

    depend = 'depend' if (cmake or headers) else 'exec_depend'
    parts = ['.. GENERATED_CONTENT by rosdoc2.verbs.build.library_rst.',
             heading(title, '='), '.. note::\n\n   ' + escape(note),
             f'To use {literal(package)} from another package, add it to that '
             f"package's {literal('package.xml')}:",
             _code('xml', [f'<{depend}>{package}</{depend}>']),
             *sections]
    return '\n\n'.join(parts) + '\n'
