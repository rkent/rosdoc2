"""
Decide what Sphinx autodoc has to mock in order to import a package's Python modules.

Documentation is normally built without the package's dependencies installed. Any module
that autodoc cannot import produces an empty page, so whatever is unavailable has to be
mocked. The functions here are called from the conf.py that rosdoc2 generates.
"""

import ast
import importlib
import importlib.util
import os
import sys
import warnings

# Folders holding copies of third-party code, which is not part of the package's API.
VENDOR_DIRECTORY_NAMES = frozenset((
    '3rdparty', '_vendor', '_vendored', 'third_party', 'thirdparty', 'vendor', 'vendored'))

# Missing on some platforms by design. Code tests for them, so mocking would mislead it.
_PLATFORM_MODULES = frozenset((
    '_msi', '_winapi', 'msilib', 'msvcrt', 'nt', 'winreg', 'winsound'))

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


def _catches_import_error(node):
    for handler in node.handlers:
        types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        if any(t is None or getattr(t, 'id', None) in _IMPORT_ERRORS for t in types):
            return True
    return False


def _imported_names(tree):
    """
    Return the top level names of the modules a file imports unconditionally.

    Imports guarded by ``except ImportError`` are left out: the code has a fallback for a
    missing module, which a mock would prevent it from using. Relative imports are the
    package's own.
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


def source_imports(python_src_directory):
    """Return the top level names imported by the modules that will be documented."""
    names = set()
    for directory, subdirectories, files in os.walk(python_src_directory):
        subdirectories[:] = [d for d in subdirectories if d not in VENDOR_DIRECTORY_NAMES]
        for filename in files:
            if not filename.endswith('.py'):
                continue
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')  # e.g. invalid escape sequences
                    with open(os.path.join(directory, filename), 'rb') as f:
                        tree = ast.parse(f.read())
            except (OSError, SyntaxError, ValueError):
                continue  # autodoc reports these itself
            names.update(_imported_names(tree))
    return names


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


def dependencies_to_mock(dependencies, python_src_directory=None):
    """Return the module names of package.xml dependencies that cannot be imported."""
    root = None
    if python_src_directory:
        root = os.path.dirname(os.path.abspath(python_src_directory))
    to_mock = []
    for dependency in dependencies:
        # Some python dependencies may be dist packages.
        name = dependency.split('python3-')[-1].split('-pip')[0].replace('-', '_')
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


def harden_mock_object():
    """
    Let autodoc's mock objects survive more of what module level code does with them.

    Without this, ``class A(mocked.Base, option=True)`` or ``mocked.Type | None`` raise,
    and the whole module is left undocumented.
    """
    # The module moved between Sphinx versions. Import it by its full name, since
    # "from sphinx.ext.autodoc import mock" gives a function of that name instead.
    for module_name in ('sphinx.ext.autodoc._dynamic._mock', 'sphinx.ext.autodoc.mock'):
        try:
            _mock = importlib.import_module(module_name)
            break
        except ImportError:
            pass
    else:
        return
    mock_class = getattr(_mock, '_MockObject', None)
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

    for name, method in methods.items():
        if name not in vars(mock_class):
            setattr(mock_class, name, method)
