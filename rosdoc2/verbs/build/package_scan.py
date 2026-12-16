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
Read a package scan file: information about a released package gathered outside it.

A tool that inspects released packages (such as distrox) can write, for each package, a
``package_scan.yaml`` file into a directory tree that rosdoc2 is pointed at with
``--package-info-directory``. The tree may have any layout: rosdoc2 finds the package's file
through ``packages.yaml`` at the top of the tree, which maps package names to paths of scan
files relative to it, or, without one, by reading every ``package_scan.yaml`` in the tree.

.. code-block:: yaml

   format_version: 1
   package: demo_nodes_cpp
   source: {version: 0.33.5}           # package.xml version that was scanned
   release: {status: installed, version: 0.33.5-1noble.20250101.000000}
   primary_type: nodes
   types: [nodes, tools, launch/config]
   type_evidence: {nodes: ['...'], ...}
   executables:
   - name: talker
     path: lib/demo_nodes_cpp/talker
     run: ros2 run demo_nodes_cpp talker
     nodes: [talker.nodl.yaml]
   nodes:
     talker.nodl.yaml:
       executables: [{name: talker, node: /talker}]
       nodl: {nodl_version: ..., ...}   # a NoDL document
   generated: {descriptions: openrouter/anthropic/claude-haiku-5.5}

Unknown keys are ignored, so later versions of the format can add fields.
"""

from dataclasses import dataclass, field
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import yaml

logger = logging.getLogger('rosdoc2')

SCAN_FILE = 'package_scan.yaml'
INDEX_FILE = 'packages.yaml'
FORMAT_VERSION = 1

# Package types, in the order they are listed.
PACKAGE_TYPES = ('interfaces', 'library', 'nodes', 'components', 'plugins', 'tools',
                 'launch/config', 'description/assets', 'build tooling', 'vendor',
                 'metapackage', 'empty')


@dataclass
class PackageScan:
    """The parts of a package scan file that rosdoc2 uses."""

    path: str
    package: str
    primary_type: str = ''
    types: Tuple[str, ...] = ()
    type_evidence: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    source_version: str = ''
    release_version: str = ''
    executables: Tuple[Dict[str, Any], ...] = ()
    # NoDL document name -> {'executables': [...], 'nodl': {...}}
    nodes: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    descriptions_by: str = ''
    # {name, type, base_class, description, host, library, mechanism} per plugin
    plugins: Tuple[Dict[str, Any], ...] = ()
    # class names of composable nodes (rclcpp_components)
    components: Tuple[str, ...] = ()
    # {name, path, run, loaded, arguments, nodes, includes, opaque} per launch file
    launch_files: Tuple[Dict[str, Any], ...] = ()
    # how to use the package as a library: cmake, headers, python, pkg_config
    library: Dict[str, Any] = field(default_factory=dict)
    # {path, kind, source, nodes, launch_files} per installed config file
    config_files: Tuple[Dict[str, Any], ...] = ()
    # robot_models, semantic_models, worlds, sim_models, maps, files
    assets: Dict[str, Any] = field(default_factory=dict)
    # {hook, variables: [{name, operation, value, if_exists}], script} per environment hook
    environment: Tuple[Dict[str, Any], ...] = ()
    # {name, kind, file, find_package, params, options, one_value, multi_value,
    #  description, public, internal} per CMake function or macro
    cmake_functions: Tuple[Dict[str, Any], ...] = ()


def find_scan_file(directory: str, package: str) -> Optional[str]:
    """Return the path of the package's scan file under directory, or None."""
    index_path = os.path.join(directory, INDEX_FILE)
    if os.path.isfile(index_path):
        try:
            with open(index_path, 'r') as f:
                index = yaml.safe_load(f) or {}
            rel = (index.get('packages') or {}).get(package)
        except (OSError, yaml.YAMLError, AttributeError) as e:
            logger.warning(f"Unable to read '{index_path}': {e}")
            rel = None
        if rel:
            path = os.path.join(directory, rel)
            if os.path.basename(path) != SCAN_FILE:
                path = os.path.join(path, SCAN_FILE)
            return path if os.path.isfile(path) else None
        return None
    for root, dirs, files in os.walk(directory):
        dirs.sort()
        if SCAN_FILE in files:
            path = os.path.join(root, SCAN_FILE)
            try:
                with open(path, 'r') as f:
                    if (yaml.safe_load(f) or {}).get('package') == package:
                        return path
            except (OSError, yaml.YAMLError, AttributeError):
                continue
    return None


def _strings(value) -> Tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(v) for v in value if isinstance(v, (str, int, float)))


def parse_package_scan(data: Any, path: str, package: str
                       ) -> Tuple[Optional[PackageScan], List[str]]:
    """Return the PackageScan in data, and a warning for each problem found."""
    if not isinstance(data, dict):
        return None, [f'expected a mapping, found {type(data).__name__}']
    if data.get('format_version') != FORMAT_VERSION:
        return None, [f"unsupported format_version {data.get('format_version')!r}, "
                      f'expected {FORMAT_VERSION}']
    if data.get('package') != package:
        return None, [f"the file is for package {data.get('package')!r}, not {package!r}"]
    warnings = []
    scan = PackageScan(path=path, package=package)

    types = _strings(data.get('types'))
    unknown = [t for t in types if t not in PACKAGE_TYPES]
    if unknown:
        warnings.append(f"unknown package types {', '.join(unknown)}")
    scan.types = tuple(t for t in types if t in PACKAGE_TYPES)
    primary = data.get('primary_type')
    if isinstance(primary, str) and primary in PACKAGE_TYPES:
        scan.primary_type = primary
    elif primary:
        warnings.append(f'unknown primary_type {primary!r}')
    evidence = data.get('type_evidence')
    if isinstance(evidence, dict):
        scan.type_evidence = {t: _strings(v) for t, v in evidence.items()
                              if t in scan.types}

    source = data.get('source') if isinstance(data.get('source'), dict) else {}
    release = data.get('release') if isinstance(data.get('release'), dict) else {}
    scan.source_version = str(source.get('version') or '')
    scan.release_version = str(release.get('version') or '')

    executables = data.get('executables') or []
    if isinstance(executables, list):
        scan.executables = tuple(e for e in executables
                                 if isinstance(e, dict) and isinstance(e.get('name'), str))
    else:
        warnings.append("expected 'executables' to be a list")

    nodes = data.get('nodes') or {}
    if isinstance(nodes, dict):
        for name, entry in nodes.items():
            if not isinstance(entry, dict) or not isinstance(entry.get('nodl'), dict):
                warnings.append(f"node '{name}': expected a 'nodl' document")
                continue
            scan.nodes[str(name)] = entry
    else:
        warnings.append("expected 'nodes' to be a mapping")

    plugins = data.get('plugins') or []
    if isinstance(plugins, list):
        scan.plugins = tuple(p for p in plugins
                             if isinstance(p, dict) and isinstance(p.get('type'), str)
                             and p['type'].strip())
    else:
        warnings.append("expected 'plugins' to be a list")
    scan.components = _strings(data.get('components'))
    launch_files = data.get('launch_files') or []
    if isinstance(launch_files, list):
        scan.launch_files = tuple(e for e in launch_files
                                  if isinstance(e, dict) and isinstance(e.get('name'), str)
                                  and e['name'].strip())
    else:
        warnings.append("expected 'launch_files' to be a list")
    library = data.get('library')
    if isinstance(library, dict):
        scan.library = library
    elif library is not None:
        warnings.append("expected 'library' to be a mapping")
    config_files = data.get('config_files') or []
    if isinstance(config_files, list):
        scan.config_files = tuple(e for e in config_files
                                  if isinstance(e, dict) and isinstance(e.get('path'), str)
                                  and e['path'].strip())
    else:
        warnings.append("expected 'config_files' to be a list")
    assets = data.get('assets')
    if isinstance(assets, dict):
        scan.assets = assets
    elif assets is not None:
        warnings.append("expected 'assets' to be a mapping")
    environment = data.get('environment') or []
    if isinstance(environment, list):
        scan.environment = tuple(e for e in environment
                                 if isinstance(e, dict) and isinstance(e.get('hook'), str))
    else:
        warnings.append("expected 'environment' to be a list")
    cmake_functions = data.get('cmake_functions') or []
    if isinstance(cmake_functions, list):
        scan.cmake_functions = tuple(f for f in cmake_functions
                                     if isinstance(f, dict) and isinstance(f.get('name'), str))
    else:
        warnings.append("expected 'cmake_functions' to be a list")

    generated = data.get('generated') if isinstance(data.get('generated'), dict) else {}
    scan.descriptions_by = str(generated.get('descriptions') or '')
    return scan, warnings


def load_package_scan(build_context) -> Optional[PackageScan]:
    """
    Return the package's scan, or None if there is none.

    Read once per build from the directory given with --package-info-directory. Problems are
    logged as warnings and the documentation is built without what could not be used.
    """
    if hasattr(build_context, '_package_scan'):
        return build_context._package_scan
    build_context._package_scan = None
    directory = getattr(getattr(build_context, 'tool_options', None),
                        'package_info_directory', None)
    if not directory:
        return None
    package = build_context.package.name
    if not os.path.isdir(directory):
        logger.warning(f"The package info directory '{directory}' does not exist.")
        return None
    path = find_scan_file(directory, package)
    if path is None:
        logger.info(f"No package scan file for '{package}' in '{directory}'.")
        return None
    try:
        with open(path, 'r') as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        logger.warning(f"Unable to read package scan file '{path}': {e}")
        return None
    scan, warnings = parse_package_scan(data, path, package)
    for warning in warnings:
        logger.warning(f"In '{path}': {warning}")
    if scan is not None:
        logger.info(f"Using package scan file '{path}'")
        version = build_context.package.version
        if scan.source_version and version and scan.source_version != version:
            logger.warning(
                f"The package scan file '{path}' was made from version "
                f'{scan.source_version} of {package}, but this is version {version}.')
    build_context._package_scan = scan
    return scan
