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
Render the Vendored Library page of a vendor package.

From the ``vendor`` mapping of a package scan file (every key optional)::

    vendor:
      mechanism: ament_vendor              # or ExternalProject, FetchContent; null
      upstream:                            # one per ament_vendor / ExternalProject_Add /
      - target: yaml_cpp_vendor            #   FetchContent_Declare call
        url: https://github.com/jbeder/yaml-cpp.git
        vcs_type: git                      # or archive, ...
        version: 0.8.0                     # tag, branch or commit
        url_hash: SHA256=...
        patches: [patches/0001-x.patch]
        cmake_args: [...]
      find_package: {name: yaml-cpp, version: 0.8.0}   # the system copy it looks for
      bundled: false                       # the release ships its own build of it
      bundled_files: 0
      bundled_in: [opt/yaml_cpp_vendor/]
      cmake_configs: [yaml-cpp]            # CMake configs of the vendored code it installs
      system_depends:                      # package.xml dependencies that are rosdep keys
      - key: yaml-cpp
        packages: [libyaml-cpp-dev]        # what rosdep installs on this Ubuntu (null: no
                                           #   rule for it); installer: pip, ... if not apt
        build_only: true                   # only a build_depend / buildtool_depend
      ubuntu: noble                        # the Ubuntu release keys were resolved for

Older scan files list ``system_depends`` as plain key names.
"""

import re
from typing import Any, Dict, List, Optional

from .config_rst import code_block
from .nodl.rst import escape, heading, literal
from .package_scan import PackageScan

PAGE_TITLE = 'Vendored Library'
DOCNAME = 'vendor'

COMMIT = re.compile(r'^[0-9a-f]{40}$')
MAX_PATCHES_LISTED = 8


def _url(url: str) -> str:
    if not url:
        return ''
    if '${' in url or not re.match(r'^(https?|ftp)://\S+$', url):
        return literal(url)
    return f'`{escape(url)} <{url}>`__'


def _version(entry: Dict[str, Any]) -> str:
    version = str(entry.get('version') or '')
    if not version:
        return ''
    if COMMIT.match(version):
        return f'commit {literal(version[:12])}'
    return literal(version)


def project_name(url: str) -> str:
    """Return a short project name from an upstream URL (yaml-cpp, onnxruntime, ...)."""
    m = re.match(r'^[a-z]+://([^/]+)/(.*)$', url)
    if not m or '${' in url:
        return ''
    host, parts = m.group(1), [p for p in m.group(2).split('/') if p]
    if host in ('github.com', 'gitlab.com', 'bitbucket.org') and len(parts) >= 2:
        name = parts[1]
    elif parts:
        name = parts[-1]
    else:
        return ''
    return re.sub(r'(\.git|\.tar\.gz|\.tgz|\.tar\.bz2|\.tar\.xz|\.zip)$', '', name)


def _upstream(entry: Dict[str, Any]) -> str:
    """Return one upstream source as a phrase: name, version, patches, URL."""
    url = str(entry.get('url') or '')
    name = project_name(url)
    details = []
    version = _version(entry)
    if version:
        details.append(version)
    patches = [str(p) for p in entry.get('patches') or [] if p]
    if patches:
        listed = ', '.join(literal(p.rsplit('/', 1)[-1]) for p in patches[:MAX_PATCHES_LISTED])
        more = f' and {len(patches) - MAX_PATCHES_LISTED} more' \
            if len(patches) > MAX_PATCHES_LISTED else ''
        details.append(f'{len(patches)} patch{"es" if len(patches) > 1 else ""}: '
                       f'{listed}{more}')
    text = f'**{escape(name)}**' if name else ''
    if details:
        text += f' ({"; ".join(details)})'
    if url:
        text += f' from {_url(url)}' if text else _url(url)
    return text.strip()


def _config(vendor: Dict[str, Any]) -> str:
    """
    Return the CMake package name to find_package.

    That is the one it looks for, if installed or if the release uses the system copy,
    else the first config it installs.
    """
    found = vendor.get('find_package') or {}
    configs = [str(c) for c in vendor.get('cmake_configs') or []]
    name = str(found.get('name') or '')
    if name and (name in configs or not vendor.get('bundled')):
        return name
    return configs[0] if configs else ''


def _details(entry: Dict[str, Any]) -> List[str]:
    """Return the rst of one upstream project's section, after its heading."""
    out = []
    facts = []
    url = str(entry.get('url') or '')
    if url:
        facts.append(f'* Source: {_url(url)}')
    if entry.get('vcs_type'):
        facts.append(f'* Kind: {literal(str(entry["vcs_type"]))}')
    if entry.get('version'):
        facts.append(f'* Version: {literal(str(entry["version"]))}')
    if entry.get('url_hash'):
        facts.append(f'* Checksum: {literal(str(entry["url_hash"]))}')
    if entry.get('target'):
        facts.append(f'* CMake target in this package: {literal(str(entry["target"]))}')
    if facts:
        out += facts + ['']
    patches = [str(p) for p in entry.get('patches') or [] if p]
    if patches:
        out += ['Patches applied, in the package source:', '']
        out += [f'* {literal(p)}' for p in patches] + ['']
    args = [str(a) for a in entry.get('cmake_args') or [] if a]
    if args:
        out += ['CMake arguments it is built with:', '', code_block('text', '\n'.join(args)),
                '']
    return out


def _system_depends(vendor: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return the system dependencies as dicts, also from the older list of names."""
    out = []
    for item in vendor.get('system_depends') or []:
        if isinstance(item, str) and item:
            out.append({'key': item})
        elif isinstance(item, dict) and item.get('key'):
            out.append(item)
    return out


def _installs(dep: Dict[str, Any]) -> List[str]:
    """Return the names of what a dependency installs: its packages, else its key."""
    packages = dep.get('packages')
    return [str(p) for p in packages] if isinstance(packages, list) else [str(dep['key'])]


def _dependency(dep: Dict[str, Any], ubuntu: str) -> str:
    """Return one rosdep key and what it installs."""
    key = str(dep['key'])
    text = literal(key)
    if 'packages' not in dep:
        return text
    packages = dep['packages']
    where = f'Ubuntu {ubuntu}' if ubuntu else 'Ubuntu'
    if packages is None:
        return f'{text} (no rosdep rule for {where})'
    if not packages:
        return f'{text} (installs nothing on {where})'
    installer = f'{dep["installer"]} ' if dep.get('installer') else ''
    if packages == [key] and not installer:
        return text
    return f'{text} → {installer}' + ', '.join(literal(str(p)) for p in packages)


def render_vendor_page(scan: PackageScan, has_library_page: bool = False) -> Optional[str]:
    """Return the rst of the Vendored Library page, or None with nothing to say."""
    vendor = scan.vendor
    if not vendor:
        return None
    upstream = [u for u in vendor.get('upstream') or [] if isinstance(u, dict)
                and (u.get('url') or u.get('version'))]
    found = vendor.get('find_package') or {}
    looks_for = ''
    if found.get('name'):
        call = ' '.join([str(found['name'])] + ([str(found['version'])]
                                                if found.get('version') else []))
        looks_for = literal(f'find_package({call})')
    if not (upstream or looks_for or vendor.get('bundled')):
        return None
    lines: List[str] = [heading(PAGE_TITLE, '='), '']
    how = f', fetched by {literal(vendor["mechanism"])}' if vendor.get('mechanism') else ''
    if len(upstream) == 1:
        lines += [f'{literal(scan.package)} vendors {_upstream(upstream[0])}{how}.', '']
    elif upstream:
        lines += [f'{literal(scan.package)} vendors these projects{how}:', '']
        lines += [f'* {_upstream(u)}' for u in upstream]
        lines.append('')

    depends = _system_depends(vendor)
    run_depends = [d for d in depends if not d.get('build_only')]
    build_depends = [d for d in depends if d.get('build_only')]
    ubuntu = str(vendor.get('ubuntu') or '')
    installs = [name for d in run_depends for name in _installs(d)]
    it = 'them' if len(upstream) > 1 else 'it'
    if vendor.get('bundled'):
        where = ', '.join(literal(w) for w in vendor.get('bundled_in') or [])
        count = vendor.get('bundled_files') or 0
        text = (f'This release includes its own build of {it} ({count} files' if upstream
                else f'This release installs its own copy ({count} files')
        text += f' in {where})' if where else ')'
        if looks_for:
            text += f', made because {looks_for} found no suitable system copy'
        lines += [text + '.', '']
    else:
        text = f'This release does not include its own build of {it}: '
        if looks_for:
            text += f'{looks_for} found the system copy when it was built'
        else:
            text += 'it uses the system copy'
        if installs:
            text += (', and installing it installs '
                     + ', '.join(literal(n) for n in installs))
        lines += [text + '.', '']

    lines += [heading('Using it', '-'), '']
    usage = ['Depend on it in ``package.xml``:', '',
             code_block('xml', f'<depend>{scan.package}</depend>'), '']
    config = _config(vendor)
    if config:
        usage += ['Then find it in ``CMakeLists.txt``:', '',
                  code_block('cmake', f'find_package({config} REQUIRED)'), '']
    lines += usage
    configs = [str(c) for c in vendor.get('cmake_configs') or []]
    if len(configs) > 1 or (configs and configs[0] != config):
        lines += ['CMake packages it installs: '
                  + ', '.join(literal(c) for c in configs) + '.', '']
    if has_library_page:
        lines += ['See :doc:`library` for its targets and headers.', '']
    elif not vendor.get('bundled') and installs:
        lines += ['Its headers and libraries come from the system package'
                  + ('s ' if len(installs) > 1 else ' ')
                  + ', '.join(literal(n) for n in installs) + '.', '']

    if upstream:
        lines += [heading('Upstream sources', '-'), '']
        names = {}
        for entry in upstream:
            name = project_name(str(entry.get('url') or '')) or str(entry.get('target') or '')
            name = name or f'Source {len(names) + 1}'
            names[name] = names.get(name, 0) + 1
            title = name if names[name] == 1 else f'{name} ({names[name]})'
            lines += [heading(title, '~'), ''] + _details(entry)

    about = []
    if vendor.get('homepage'):
        about.append(f'* Home page: {_url(str(vendor["homepage"]))}')
    licenses = [str(x) for x in vendor.get('license') or [] if x]
    if licenses:
        about.append('* License (from ``package.xml``): '
                     + ', '.join(escape(x) for x in licenses))
    resolved = any('packages' in d for d in depends)
    where = f'Ubuntu {ubuntu} packages' if ubuntu else 'Ubuntu packages'
    label = f'rosdep keys → {where}' if resolved else 'rosdep keys'
    if run_depends:
        about.append(f'* System dependencies ({label}): '
                     + ', '.join(_dependency(d, ubuntu) for d in run_depends))
    if build_depends:
        about.append(f'* Needed only to build it ({label}): '
                     + ', '.join(_dependency(d, ubuntu) for d in build_depends))
    if about:
        lines += [heading('About', '-'), ''] + about + ['']
    return '\n'.join(lines).rstrip() + '\n'
