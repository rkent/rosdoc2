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
Render the Plugins page from the plugins and components of a package scan file.

Each entry of the scan file's ``plugins`` list may have (all but ``type`` optional)::

    - type: nav2_controller::SimpleGoalChecker     # class, or module:attr for entry points
      name: nav2_controller::SimpleGoalChecker     # name the host loads it by
      base_class: nav2_core::GoalChecker
      description: Checks if current pose is within goal window for x,y and yaw
      host: nav2_core                              # package (or entry point group) loading it
      library: simple_goal_checker
      mechanism: pluginlib    # pluginlib, package.xml export, entry point or ament index

``components`` is a list of composable node class names.
"""

import re
from typing import Any, Collection, Dict, List, Optional

from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Plugins'

MECHANISM_TEXT = {
    'pluginlib': 'Loaded with pluginlib by {host}.',
    'package.xml export': "Loaded by {host}, which finds them through this package's "
                          'package.xml.',
    'entry point': 'Python entry points in the group {host}.',
    'ament index': 'Registered in the ament index as {host} resources.',
}
# Hosts with a title and text of their own, in place of the mechanism's.
HOSTS = {
    'pytest11': ('pytest', 'pytest plugins (entry point group ``pytest11``): pytest loads '
                 'them in every test run where this package is installed, for example to '
                 'add markers, fixtures or command-line options.'),
}


def _text(value: Any) -> str:
    return ' '.join(value.split()) if isinstance(value, str) else ''


def page_title(scan: PackageScan) -> str:
    """Return the page's title: Plugins, Components, or Plugins and Components."""
    plugins = any(_text(p.get('type')) for p in scan.plugins)
    components = any(c.strip() for c in scan.components)
    if plugins and components:
        return 'Plugins and Components'
    return 'Components' if components else PAGE_TITLE


def _plugin_line(plugin: Dict[str, Any]) -> str:
    name, type_ = _text(plugin.get('name')), _text(plugin['type'])
    line = f'* {literal(name or type_)}'
    if name and name != type_:
        line += f' ({literal(type_)})'
    description = _text(plugin.get('description'))
    if description:
        line += f': {escape(description)}'
    return line


def _host_section(host: str, plugins: List[Dict[str, Any]]) -> str:
    mechanism = _text(plugins[0].get('mechanism'))
    if host in HOSTS:
        title, intro = HOSTS[host]
        parts = [heading(title, '-'), intro]
    else:
        parts = [heading(host or 'Other plugins', '-')]
        intro = MECHANISM_TEXT.get(mechanism)
        if intro and host:
            parts.append(intro.format(host=literal(host)))
    by_base: Dict[str, List[Dict[str, Any]]] = {}
    for plugin in plugins:
        by_base.setdefault(_text(plugin.get('base_class')), []).append(plugin)
    for base, members in by_base.items():
        if base:
            parts.append(f'Base class {literal(base)}:')
        parts.append('\n'.join(_plugin_line(p) for p in members))
    return '\n\n'.join(parts)


NODL_SUFFIX = re.compile(r'\.nodl\.ya?ml$', re.I)


def _component_item(cls: str, scan: PackageScan, node_pages: Collection[str]) -> str:
    """Return the bullet of a component, linking the pages of the nodes it creates."""
    links, seen = [], set()
    for spec, entry in sorted(scan.nodes.items()):
        for comp in (entry or {}).get('components') or []:
            if not isinstance(comp, dict) or _text(comp.get('class')) != cls:
                continue
            docname = NODL_SUFFIX.sub('', spec)
            shown = _text(comp.get('node')) or docname
            if shown in seen:  # the same node started by several executables: link it once
                continue
            seen.add(shown)
            if docname in node_pages and re.fullmatch(r'[\w./-]+', docname) and \
                    re.fullmatch(r'[\w./~-]+', shown):
                links.append(f':doc:`{shown} <node_interfaces/{docname}>`')
            else:
                links.append(literal(shown))
    if not links:
        return f'* {literal(cls)}'
    return f"* {literal(cls)} ({'node' if len(links) == 1 else 'nodes'} {', '.join(links)})"


def render_plugins_page(scan: PackageScan, node_pages: Collection[str] = (),
                        title: Optional[str] = None) -> Optional[str]:
    """Return the rst of the Plugins page, or None if the scan file lists no plugins.

    :param node_pages: docnames (under node_interfaces/) of the node pages that exist, for
        links from the components to the nodes they create.
    :param title: the page title; page_title(scan) by default.
    """
    plugins = [p for p in scan.plugins if _text(p.get('type'))]
    components = [c for c in scan.components if c.strip()]
    if not plugins and not components:
        return None
    version = f' (version {scan.release_version})' if scan.release_version else ''
    if plugins:
        note = ('These plugins were found by installing the released package'
                f"{version}; their descriptions come from the package's plugin description "
                'files.')
    else:
        note = f'These components were found by installing the released package{version}.'
    parts = ['.. GENERATED_CONTENT by rosdoc2.verbs.build.plugins_rst.',
             heading(title or page_title(scan), '='), '.. note::\n\n   ' + escape(note)]

    by_host: Dict[str, List[Dict[str, Any]]] = {}
    for plugin in plugins:
        by_host.setdefault(_text(plugin.get('host')), []).append(plugin)
    for host in sorted(by_host, key=lambda h: (h == '', h)):
        parts.append(_host_section(host, by_host[host]))

    if components:
        if plugins:  # with only components, the page title says it
            parts.append(heading('Components', '-'))
        parts.append('Composable nodes. Load one into a running component container with '
                     f'{literal(f"ros2 component load <container> {scan.package} <class>")}.')
        parts.append('\n'.join(_component_item(c, scan, node_pages) for c in components))
    return '\n\n'.join(parts) + '\n'
