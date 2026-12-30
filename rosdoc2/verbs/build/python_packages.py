"""Find the Python packages which a ROS package installs, whatever they are called."""

import ast
import logging
import os
import re

import setuptools

logger = logging.getLogger('rosdoc2')

_CMAKE_COMMENT = re.compile(r'#.*')
_CMAKE_PROJECT = re.compile(r'\bproject\s*\(\s*([^\s)]+)', re.IGNORECASE)
_CMAKE_SET = re.compile(r'\bset\s*\(\s*(\w+)\s+([^\s)]+)\s*\)', re.IGNORECASE)
_CMAKE_INSTALL = re.compile(r'\bament_python_install_package\s*\(([^)]*)\)', re.IGNORECASE)
_CMAKE_VARIABLE = re.compile(r'\$\{(\w+)\}')

# Code which is not part of the package's API.
_TEST_NAMES = frozenset(('test', 'tests'))


class _NotStatic(Exception):
    """A value in setup.py which is not known without running it."""


def _is_api_package(package_directory, directory):
    relative = os.path.relpath(directory, package_directory)
    return os.path.isdir(directory) and not _TEST_NAMES.intersection(relative.split(os.sep))


def cmake_python_packages(package_directory):
    """Return the folders which CMakeLists.txt gives to ament_python_install_package()."""
    try:
        with open(os.path.join(package_directory, 'CMakeLists.txt'), errors='replace') as f:
            text = _CMAKE_COMMENT.sub('', f.read())
    except OSError:
        return []

    variables = {
        name: value.strip('"') for name, value in _CMAKE_SET.findall(text)}
    project = _CMAKE_PROJECT.search(text)
    # Some packages set PROJECT_NAME themselves and then use project(${PROJECT_NAME}).
    if project and '${PROJECT_NAME}' not in project.group(1):
        variables['PROJECT_NAME'] = project.group(1).strip('"')
    for name in ('CMAKE_CURRENT_SOURCE_DIR', 'CMAKE_SOURCE_DIR', 'PROJECT_SOURCE_DIR'):
        variables[name] = package_directory

    def expand(value):
        for _ in range(5):  # a variable's value can use other variables
            value = _CMAKE_VARIABLE.sub(lambda m: variables.get(m.group(1), m.group(0)), value)
        return value

    found = []
    for arguments in _CMAKE_INSTALL.findall(text):
        arguments = [expand(argument.strip('"')) for argument in arguments.split()]
        if not arguments:
            continue
        name = directory = arguments[0]
        if 'PACKAGE_DIR' in arguments[:-1]:
            directory = arguments[arguments.index('PACKAGE_DIR') + 1]
        directory = os.path.normpath(os.path.join(package_directory, directory))
        # sphinx-apidoc names modules after the folder, so the two must agree.
        if os.path.basename(directory) == name and directory not in found \
                and _is_api_package(package_directory, directory):
            found.append(directory)
    return found


def setup_py_packages(package_directory):
    """Return the folders of the top level packages in setup.py, which is not run."""
    try:
        with open(os.path.join(package_directory, 'setup.py'), 'rb') as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError, ValueError):
        return []

    variables = {}

    def evaluate(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in variables:
            return evaluate(variables[node.id])
        if isinstance(node, (ast.List, ast.Tuple)):
            return [evaluate(element) for element in node.elts]
        if isinstance(node, ast.Dict) and None not in node.keys:
            return {evaluate(k): evaluate(v) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return evaluate(node.left) + evaluate(node.right)
        if isinstance(node, ast.Call) and \
                getattr(node.func, 'id', getattr(node.func, 'attr', None)) == 'find_packages':
            options = dict(zip(('where', 'exclude', 'include'), map(evaluate, node.args)))
            options.update({k.arg: evaluate(k.value) for k in node.keywords if k.arg})
            options['where'] = os.path.join(package_directory, options.get('where', '.'))
            return setuptools.find_packages(**options)
        raise _NotStatic()

    setup_call = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            # A name defined by itself would never finish.
            name = node.targets[0].id
            if not any(getattr(n, 'id', None) == name for n in ast.walk(node.value)):
                variables[name] = node.value
        elif isinstance(node, ast.Call) and \
                getattr(node.func, 'id', getattr(node.func, 'attr', None)) == 'setup':
            setup_call = node
    if setup_call is None:
        return []

    keywords = {k.arg: k.value for k in setup_call.keywords}
    try:
        packages = evaluate(keywords['packages']) if 'packages' in keywords else []
        package_dir = evaluate(keywords['package_dir']) if 'package_dir' in keywords else {}
        found = []
        for name in packages:
            if '.' in name:
                continue
            directory = package_dir.get(name, os.path.join(package_dir.get('', '.'), name))
            directory = os.path.normpath(os.path.join(package_directory, directory))
            if os.path.basename(directory) == name and directory not in found \
                    and _is_api_package(package_directory, directory):
                found.append(directory)
        return found
    except (_NotStatic, AttributeError, RecursionError, TypeError, ValueError):
        return []


def find_python_source(package_directory, package_name):
    """
    Return the folder of the Python package to document, or None.

    A Python package with the ROS package's name is preferred, in the package's folder or
    in ``src``. Otherwise it is the one which CMakeLists.txt or setup.py installs.
    """
    package_directory = os.path.abspath(package_directory)
    for where in (package_directory, os.path.join(package_directory, 'src')):
        if package_name in setuptools.find_packages(where=where):
            return os.path.join(where, package_name)

    for find in (cmake_python_packages, setup_py_packages):
        found = find(package_directory)
        if len(found) == 1:
            return found[0]
        if found:
            names = ', '.join(os.path.relpath(path, package_directory) for path in found)
            logger.warning(
                f'Several Python packages are installed ({names}) and none is named '
                f"'{package_name}'. Please choose one with 'python_source' in 'rosdoc2.yaml'.")
            return None
    return None
