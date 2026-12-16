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
Render the Environment Variables page from the ``environment`` list of a package scan file.

Each entry is one environment hook the package installs (all but ``hook`` optional)::

    environment:
    - hook: environment/1.ros_distro       # under share/<package>, without extension
      variables:
      - {name: ROS_DISTRO, operation: set, value: jazzy}
      - {name: GZ_SIM_RESOURCE_PATH, operation: prepend, value: <prefix>/share,
         if_exists: true}                  # operations: set, set if unset, prepend, append
      - {name: PATH, operation: prepend, value: <prefix>/opt/v/bin, if_exists: true,
         installed: false}                 # a path the released package does not install
      script: ...                          # a shell hook that does more than set variables

Only hooks beyond the standard ones (PATH, LD_LIBRARY_PATH, PYTHONPATH, AMENT_PREFIX_PATH)
are listed.
"""

from typing import Any, Dict, List, Optional

from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Environment Variables'
DOCNAME = 'environment'


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ''


def _dicts(value: Any) -> List[Dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, (list, tuple)) \
        else []


def _change(var: Dict[str, Any]) -> str:
    """Return what a hook does to a variable, in words."""
    operation = _text(var.get('operation'))
    value = var.get('value')
    value = str(value) if isinstance(value, (str, int, float)) else ''
    shown = literal(value) if value.strip() else 'an empty value'
    if operation in ('prepend', 'append'):
        text = f'{"prepends" if operation == "prepend" else "appends"} {shown}'
        if var.get('installed') is False:
            text += (' (only if it exists, and the released package does not install it, so '
                     'this has no effect)' if var.get('if_exists') else
                     ' (the released package does not install it)')
        elif var.get('if_exists'):
            text += ' (if it exists)'
    elif operation == 'set if unset':
        text = f'sets it to {shown} if it is not set already'
    else:
        text = f'sets it to {shown}'
    return text


def render_environment_page(scan: PackageScan) -> Optional[str]:
    """Return the rst of the Environment Variables page, or None if nothing is set."""
    hooks = [h for h in _dicts(scan.environment) if _text(h.get('hook'))]
    hooks = [h for h in hooks if _dicts(h.get('variables')) or _text(h.get('script'))]
    if not hooks:
        return None
    # Variables in the order hooks set them, with what each hook does.
    by_name: Dict[str, List[str]] = {}
    for hook in hooks:
        for var in _dicts(hook.get('variables')):
            name = _text(var.get('name'))
            if name:
                change, where = _change(var), f"hook {literal(hook['hook'])}"
                by_name.setdefault(name, []).append(
                    f'{change[:-1]}; {where})' if change.endswith(')') else f'{change} ({where})')
    out = [heading(PAGE_TITLE, '='),
           f'Sourcing the setup script of the install prefix that holds '
           f'{literal(scan.package)} (for the released package, '
           f'{literal("source /opt/ros/<distro>/setup.bash")}) runs its environment hooks, '
           f'which change these variables. {literal("<prefix>")} is that install prefix. '
           'The standard changes every package of its kind makes (to PATH, '
           'LD_LIBRARY_PATH, PYTHONPATH and AMENT_PREFIX_PATH for its own folders) are not '
           'listed.']
    if by_name:
        items = []
        for name, changes in by_name.items():
            if len(changes) == 1:
                items.append(f'* {literal(name)}: {changes[0]}.')
            else:
                nested = '\n'.join(f'  * {c}' for c in changes)
                items.append(f'* {literal(name)}:\n\n{nested}\n')
        out.extend([heading('Variables', '-'), '\n'.join(items)])
    scripts = [h for h in hooks if _text(h.get('script'))]
    if scripts:
        out.append(heading('Hook Scripts', '-'))
        out.append('These hooks are shell scripts that do more than set variables:')
        for hook in scripts:
            body = '\n'.join(('   ' + line).rstrip() for line in hook['script'].split('\n'))
            out.append(f"{literal(hook['hook'] + '.sh')}:\n\n.. code-block:: bash\n\n{body}")
    version = f' (version {scan.release_version})' if scan.release_version else ''
    out.insert(1, '.. note::\n\n   ' + escape(
        f'This was read from the environment hooks the released package{version} '
        'installs.'))
    return '\n\n'.join(out) + '\n'
