"""
Decide what Sphinx autodoc has to mock in order to import a package's Python modules.

Documentation is normally built without the package's dependencies installed. Any module
that autodoc cannot import produces an empty page, so whatever is unavailable has to be
mocked. The functions here are called from the conf.py that rosdoc2 generates.
"""

import ast
import glob
import importlib
import importlib.machinery
import importlib.metadata
import importlib.util
import os
import re
import sys
import warnings

# Folders holding copies of third-party code, which is not part of the package's API.
VENDOR_DIRECTORY_NAMES = frozenset((
    '3rdparty', '_vendor', '_vendored', 'third_party', 'thirdparty', 'vendor', 'vendored'))

# Missing on some platforms by design. Code tests for them, so mocking would mislead it.
_PLATFORM_MODULES = frozenset((
    '_msi', '_winapi', 'msilib', 'msvcrt', 'nt', 'winreg', 'winsound'))

# Packages whose import name differs in case from the name of the dependency.
_QT_NAMES = {name.lower(): name for name in ('PyQt5', 'PyQt6', 'PySide2', 'PySide6')}

_IMPORT_ERRORS = frozenset(('BaseException', 'Exception', 'ImportError', 'ModuleNotFoundError'))


def find_vendor_directories(python_src_directory):
    """Return the folders of vendored code inside a Python source directory."""
    found = []
    for directory, subdirectories, _ in os.walk(python_src_directory):
        for name in sorted(subdirectories):
            if name in VENDOR_DIRECTORY_NAMES:
                found.append(os.path.join(directory, name))
        subdirectories[:] = [d for d in subdirectories if d not in VENDOR_DIRECTORY_NAMES]
    return sorted(found)


def _gives_up(handler):
    """Check if an exception handler ends by raising or exiting, so it has no fallback."""
    last = handler.body[-1]
    if isinstance(last, ast.Raise):
        return True
    call = last.value if isinstance(last, ast.Expr) else None
    return isinstance(call, ast.Call) and \
        getattr(call.func, 'id', getattr(call.func, 'attr', None)) in ('_exit', 'exit', 'quit')


def _catches_import_error(node):
    for handler in node.handlers:
        if _gives_up(handler):
            continue
        types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        if any(t is None or getattr(t, 'id', None) in _IMPORT_ERRORS for t in types):
            return True
    return False


def _imported_names(tree):
    """
    Return the top level names of the modules a file imports unconditionally.

    Imports guarded by ``except ImportError`` are left out: the code has a fallback for a
    missing module, which a mock would prevent it from using. That is not so if all it does
    is raise another error or exit. Relative imports are the package's own.
    """
    names = set()
    nodes = [tree]
    while nodes:
        node = nodes.pop()
        if isinstance(node, ast.Import):
            names.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if not node.level:
                names.add(node.module.split('.')[0])
        elif isinstance(node, ast.Try) and _catches_import_error(node):
            nodes.extend(node.handlers + node.orelse + node.finalbody)
        else:
            nodes.extend(ast.iter_child_nodes(node))
    return names


def _parsed_files(python_src_directory):
    """Yield the path and syntax tree of the files that will be documented."""
    for directory, subdirectories, files in os.walk(python_src_directory):
        subdirectories[:] = [d for d in subdirectories if d not in VENDOR_DIRECTORY_NAMES]
        for filename in files:
            if not filename.endswith('.py'):
                continue
            path = os.path.join(directory, filename)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')  # e.g. invalid escape sequences
                    with open(path, 'rb') as f:
                        tree = ast.parse(f.read())
            except (OSError, SyntaxError, ValueError):
                continue  # autodoc reports these itself
            yield path, tree


def source_imports(python_src_directory):
    """Return the top level names imported by the modules that will be documented."""
    names = set()
    for _, tree in _parsed_files(python_src_directory):
        names.update(_imported_names(tree))
    return names


def _full_module_names(tree, module, is_package):
    """
    Return the full names of the modules which a file imports.

    As in _imported_names(), imports guarded by ``except ImportError`` are left out.
    """
    top = module.split('.')[0]
    # Relative names start from the folder the file is in.
    parents = module.split('.') if is_package else module.split('.')[:-1]
    constants = {
        target.id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        for target in node.targets if isinstance(target, ast.Name)}

    names = set()
    nodes = [tree]
    while nodes:
        node = nodes.pop()
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if not node.level:
                names.add(node.module)
            elif node.module and node.level <= len(parents):
                base = parents[:len(parents) - node.level + 1]
                names.add('.'.join(base + [node.module]))
        elif isinstance(node, ast.Try) and _catches_import_error(node):
            nodes.extend(node.handlers + node.orelse + node.finalbody)
        else:
            if isinstance(node, ast.Call) and node.args and \
                    getattr(node.func, 'id', getattr(node.func, 'attr', None)) \
                    == 'import_c_library':
                # rpyutils.import_c_library('._extension', 'package')
                values = node.args + [k.value for k in node.keywords if k.arg == 'package']
                values = [
                    constants.get(v.id) if isinstance(v, ast.Name) else getattr(v, 'value', None)
                    for v in values]
                name = values[0]
                if isinstance(name, str) and name.startswith('.'):
                    package = values[1] if len(values) > 1 else None
                    name = (package if isinstance(package, str) else top) + name
                if isinstance(name, str):
                    names.add(name)
            nodes.extend(ast.iter_child_nodes(node))
    return names


def _imported_modules(source):
    """Return the full names of the modules imported by the files that will be documented."""
    root = os.path.dirname(source)
    names = set()
    for path, tree in _parsed_files(source):
        module, is_package = _module_name(path, root)
        names.update(_full_module_names(tree, module, is_package))
    return names


def _unguarded_from_imports(tree):
    """Return the ``from ... import`` statements which have no fallback if they fail."""
    found = []
    nodes = [tree]
    while nodes:
        node = nodes.pop()
        if isinstance(node, ast.ImportFrom):
            found.append(node)
        elif isinstance(node, ast.Try) and _catches_import_error(node):
            nodes.extend(node.handlers + node.orelse + node.finalbody)
        else:
            nodes.extend(ast.iter_child_nodes(node))
    return found


def _imported_members(tree, module, is_package):
    """Return (package, name) for each name a file imports from its own top level package."""
    top = module.split('.')[0]
    parents = module.split('.') if is_package else module.split('.')[:-1]
    members = set()
    for node in _unguarded_from_imports(tree):
        if not node.level:
            package = node.module
        elif node.level <= len(parents):
            base = parents[:len(parents) - node.level + 1]
            package = '.'.join(base + ([node.module] if node.module else []))
        else:
            continue
        if package.split('.')[0] == top:
            members.update((package, alias.name) for alias in node.names if alias.name != '*')
    return members


def _defines(tree, package, name):
    """
    Check if the ``__init__.py`` of a package may define a name.

    Importing the name from the package itself does not define it.
    """
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in (name, '__getattr__'):
                return True
        elif isinstance(node, ast.Name):
            if node.id == name and isinstance(node.ctx, ast.Store):
                return True
        elif isinstance(node, ast.Import):
            if any((a.asname or a.name.split('.')[0]) == name for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            itself = not node.module if node.level == 1 else \
                not node.level and node.module == package
            for alias in node.names:
                if alias.name == '*' or (alias.asname or alias.name) == name and not (
                        itself and alias.name == name):
                    return True
    return False


def _missing_members(source):
    """Return the modules without a file which are imported as ``from package import module``."""
    root = os.path.dirname(source)
    packages = {}
    members = set()
    for path, tree in _parsed_files(source):
        module, is_package = _module_name(path, root)
        if is_package:
            packages[module] = tree
        members.update(_imported_members(tree, module, is_package))
    return {
        f'{package}.{name}' for package, name in members
        if package in packages and not _defines(packages[package], package, name)
        and _first_missing(f'{package}.{name}', root)}


def _module_name(path, root):
    """Return the full name of the module in a file, and if it is a package."""
    parts = os.path.relpath(path, root)[:-len('.py')].split(os.sep)
    is_package = parts[-1] == '__init__'
    return '.'.join(parts[:-1] if is_package else parts), is_package


def _first_missing(name, root):
    """Return the shortest part of a module's name which has no file or folder, or None."""
    parts = name.split('.')
    for count in range(1, len(parts) + 1):
        path = os.path.join(root, *parts[:count])
        if os.path.isdir(path):
            continue
        # Python source, or a compiled module such as name.cpython-312-x86_64-linux-gnu.so
        found = glob.glob(glob.escape(path) + '.*')
        if any(f.endswith(('.py', '.so', '.pyd')) for f in found):
            return None
        return '.'.join(parts[:count])
    return None


def missing_own_modules(python_src_directory):
    """
    Return the modules of the package which it imports, but which its source does not have.

    These are compiled extensions, or Python generated when the package is built. They are
    missing even if the package is installed, as its source is found first.
    """
    if not python_src_directory or not os.path.isdir(python_src_directory):
        return []
    source = os.path.abspath(python_src_directory)
    root = os.path.dirname(source)
    own = os.path.basename(source) + '.'
    missing = {
        _first_missing(name, root) for name in _imported_modules(source) if name.startswith(own)}
    return sorted((missing - {None}) | _missing_members(source))


def _circular_modules(source):
    """Return the modules of a package which import each other, directly or not."""
    root = os.path.dirname(source)
    files = {_module_name(path, root)[0]: (path, tree) for path, tree in _parsed_files(source)}
    imports = {}
    for module, (path, tree) in files.items():
        is_package = _module_name(path, root)[1]
        names = _full_module_names(tree, module, is_package)
        names |= {f'{p}.{name}' for p, name in _imported_members(tree, module, is_package)}
        imports[module] = (names & files.keys()) - {module}

    def reached(module):
        seen = set()
        pending = [module]
        while pending:
            new = imports[pending.pop()] - seen
            seen |= new
            pending.extend(new)
        return seen

    return sorted(module for module in files if module in reached(module))


def import_circular_modules(python_src_directory, mocked):
    """
    Import the modules of a package which import each other.

    Such modules can often be imported only in a certain order, which autodoc does not know.
    Those which have been imported once stay available to it.

    :param mocked: names of the modules to mock
    """
    if not python_src_directory or not os.path.isdir(python_src_directory):
        return
    mock = _find_mock_module()
    modules = _circular_modules(os.path.abspath(python_src_directory))
    if mock is None or not modules:
        return
    with mock.mock(mocked):
        # A module which fails may succeed once those after it have been imported.
        for _ in range(2):
            failed = []
            for module in modules:
                try:
                    importlib.import_module(module)
                except (Exception, SystemExit):  # noqa: B902
                    failed.append(module)  # autodoc reports it if it fails again.
            modules = failed


def is_available(name, package_root=None):
    """
    Check, without importing it, that a module can be imported.

    The package's folder is on ``sys.path``, so a plain folder in it (``launch/`` for
    instance) imports as an empty namespace package when the real module of that name is
    not installed. Such a module is not available.
    """
    try:
        spec = importlib.util.find_spec(name)
    except Exception:  # noqa: B902
        return False
    if spec is None:
        return False
    if package_root is None or spec.origin not in (None, 'namespace'):
        return True
    root = os.path.join(os.path.abspath(package_root), '')
    locations = list(spec.submodule_search_locations or [])
    return not all(os.path.abspath(path).startswith(root) for path in locations)


def unavailable_imports(python_src_directory):
    """Return the modules the package imports which are not installed."""
    if not python_src_directory or not os.path.isdir(python_src_directory):
        return []
    source = os.path.abspath(python_src_directory)
    root = os.path.dirname(source)
    names = source_imports(source) - _PLATFORM_MODULES - {os.path.basename(source)}
    return sorted(name for name in names if not is_available(name, root))


def _is_on_disk(name):
    """Check, without importing anything, that the file or folder of a module is found."""
    parts = name.split('.')
    spec = importlib.util.find_spec(parts[0])
    for count in range(2, len(parts) + 1):
        if spec is None or spec.submodule_search_locations is None:
            return False
        spec = importlib.machinery.PathFinder.find_spec(
            '.'.join(parts[:count]), list(spec.submodule_search_locations))
    return spec is not None


def missing_submodules(python_src_directory, mocked=()):
    """
    Return the modules the package imports which its installed dependencies do not have.

    This happens when the installed version of a dependency is not the one the source was
    written for. Only the missing module is returned, so the rest of the dependency is used.

    :param mocked: names of modules which will be mocked anyway
    """
    if not python_src_directory or not os.path.isdir(python_src_directory):
        return []
    source = os.path.abspath(python_src_directory)
    root = os.path.dirname(source)
    skipped = _PLATFORM_MODULES | {os.path.basename(source)} | set(mocked)
    missing = set()
    for name in sorted(_imported_modules(source)):
        parts = name.split('.')
        if any('.'.join(parts[:count]) in skipped for count in range(1, len(parts) + 1)):
            continue
        if len(parts) == 1 or not is_available(parts[0], root) or _is_on_disk(name):
            continue
        # Some modules have no file, os.path and six.moves for instance. Importing tells.
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name and '.' in e.name and (name + '.').startswith(e.name + '.'):
                missing.add(e.name)
        except (Exception, SystemExit):  # noqa: B902
            pass  # Broken for another reason, which autodoc reports.
    return sorted(missing)


def dependencies_to_mock(dependencies, python_src_directory=None):
    """Return the module names of package.xml dependencies that cannot be imported."""
    root = None
    own_name = None
    if python_src_directory:
        root, own_name = os.path.split(os.path.abspath(python_src_directory))
    to_mock = []
    for dependency in dependencies:
        # Some python dependencies may be dist packages.
        name = dependency.split('python3-')[-1].split('-pip')[0].replace('-', '_')
        # Parts of Qt have their own packages, such as python3-pyqt5.qtwebengine.
        name = _QT_NAMES.get(name.split('.')[0], name)
        if name in to_mock:
            continue
        if name == own_name:
            # A ROS package with the same name as the Python package being documented.
            continue
        available = is_available(name, root)
        if available:
            try:
                importlib.import_module(name)
            except (Exception, SystemExit) as e:  # noqa: B902
                # Installed but broken: any error here must not stop the build.
                print(f"[rosdoc2] could not import '{name}', mocking it: {e!r}")
                available = False
        if not available:
            sys.modules.pop(name, None)
            to_mock.append(name)
    return to_mock


def mock_versions(mocked):
    """
    Give mocked packages a version, high enough to pass a check for a minimum one.

    Some packages check the version of a dependency when imported, and exit without it.
    """
    def normalize(name):
        return re.sub(r'[-_.]+', '_', name).lower()

    names = {normalize(name) for name in mocked}
    installed_version = importlib.metadata.version

    def version(distribution_name):
        try:
            return installed_version(distribution_name)
        except importlib.metadata.PackageNotFoundError:
            if normalize(distribution_name) in names:
                return '9999.0.0'
            raise

    importlib.metadata.version = version


def find_own_share_directory(package_name, package_directory):
    """
    Let a package which is not installed find its own share directory, in its source.

    Some packages look for their files when they are imported, and fail without this.
    """
    try:
        import ament_index_python
        from ament_index_python import packages
    except ImportError:
        return  # It will be mocked.
    installed_directory = packages.get_package_share_directory

    def get_package_share_directory(name, *args, **kwargs):
        try:
            return installed_directory(name, *args, **kwargs)
        except packages.PackageNotFoundError:
            if name == package_name:
                return package_directory
            raise

    # get_package_share_path() uses this function too.
    packages.get_package_share_directory = get_package_share_directory
    ament_index_python.get_package_share_directory = get_package_share_directory


def _find_mock_module():
    """Return the module of autodoc with its mock objects, or None."""
    # The module moved between Sphinx versions. Import it by its full name, since
    # "from sphinx.ext.autodoc import mock" gives a function of that name instead.
    for module_name in ('sphinx.ext.autodoc._dynamic._mock', 'sphinx.ext.autodoc.mock'):
        try:
            return importlib.import_module(module_name)
        except ImportError:
            pass
    return None


def _class_annotations(cls):
    """Return the annotations of a class, or an empty dictionary if they have errors."""
    try:
        if sys.version_info >= (3, 14):
            import annotationlib
            # Names which are not defined yet do not raise.
            return annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)
        return dict(cls.__dict__.get('__annotations__', {}))
    except Exception:  # noqa: B902
        return {}


def harden_mock_object():
    """
    Let autodoc's mock objects survive more of what module level code does with them.

    Without this, ``class A(mocked.Base, option=True)`` or ``mocked.Type | None`` raise,
    and the whole module is left undocumented.
    """
    mock_class = getattr(_find_mock_module(), '_MockObject', None)
    if mock_class is None:
        return

    def new_mock(self, *args):
        return mock_class()

    def is_false(self, other):
        return False

    methods = {}
    for operator in ('add', 'and', 'floordiv', 'mod', 'mul', 'or', 'pow', 'sub', 'truediv'):
        methods[f'__{operator}__'] = new_mock
        methods[f'__r{operator}__'] = new_mock
    for operator in ('abs', 'invert', 'neg', 'pos'):
        methods[f'__{operator}__'] = new_mock
    for operator in ('ge', 'gt', 'le', 'lt'):
        methods[f'__{operator}__'] = is_false
    # "with mocked():", which must not hide an exception raised inside it.
    methods['__enter__'] = lambda self: self
    methods['__exit__'] = lambda self, *args: False
    # "mocked.REGISTRY[key] = value"
    methods['__setitem__'] = lambda self, key, value: None
    methods['__delitem__'] = lambda self, key: None
    methods['__float__'] = lambda self: 0.0
    methods['__index__'] = lambda self: 0
    methods['__int__'] = lambda self: 0
    methods['__fspath__'] = lambda self: 'mock'
    # Class keyword arguments, as in "class A(mocked.Base, option=True)".
    methods['__init_subclass__'] = classmethod(lambda cls, **kwargs: None)

    # typing.get_type_hints() and inspect.unwrap() follow __wrapped__ until there is none.
    # A mock which has every attribute keeps them going for ever.
    original_getattr = mock_class.__getattr__
    if not getattr(original_getattr, 'rosdoc2_wrapper', False):
        def getattr_without_wrapped(self, key):
            if key == '__wrapped__':
                raise AttributeError(key)
            return original_getattr(self, key)

        getattr_without_wrapped.rosdoc2_wrapper = True
        mock_class.__getattr__ = getattr_without_wrapped

    # A class with a mocked decorator is replaced by a mock, which autodoc sees through. Code
    # which reads the annotations of the class does not, so the mock needs to have them.
    original_call = mock_class.__call__
    if not getattr(original_call, 'rosdoc2_wrapper', False):
        def call_with_annotations(self, *args, **kwargs):
            result = original_call(self, *args, **kwargs)
            if len(args) == 1 and not kwargs and isinstance(args[0], type):
                result.__annotations__ = _class_annotations(args[0])
            return result

        call_with_annotations.rosdoc2_wrapper = True
        mock_class.__call__ = call_with_annotations

    for name, method in methods.items():
        if name not in vars(mock_class):
            setattr(mock_class, name, method)
