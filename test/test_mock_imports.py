"""Tests of the choice of modules to mock."""

import importlib
import importlib.metadata
import sys
import types

import pytest
from rosdoc2.verbs.build import mock_imports
from rosdoc2.verbs.build.import_report import parse_failure


def make_package(root):
    source = root / 'pkg'
    (source / 'vendor').mkdir(parents=True)
    (root / 'launch_like').mkdir()
    (source / '__init__.py').write_text('')
    (source / 'node.py').write_text(
        'import os\n'
        'import launch_like.actions\n'
        'from rosdoc2_test_missing.sub import thing\n'
        'from . import sibling\n'
        'try:\n'
        '    import rosdoc2_test_optional\n'
        'except ImportError:\n'
        '    import rosdoc2_test_fallback\n'
        'def f():\n'
        '    import rosdoc2_test_late\n')
    (source / 'vendor' / 'copied.py').write_text('import rosdoc2_test_vendored\n')
    return source


def test_unavailable_imports(tmp_path, monkeypatch):
    source = make_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    assert mock_imports.unavailable_imports(str(source)) == [
        'launch_like', 'rosdoc2_test_fallback', 'rosdoc2_test_late', 'rosdoc2_test_missing']
    assert mock_imports.find_vendor_directories(str(source)) == [str(source / 'vendor')]


def test_unavailable_imports_without_fallback(tmp_path):
    source = tmp_path / 'pkg'
    source.mkdir()
    (source / '__init__.py').write_text(
        'import sys\n'
        'try:\n'
        '    import rosdoc2_test_exits\n'
        'except ImportError:\n'
        '    print("not found")\n'
        '    sys.exit(1)\n'
        'try:\n'
        '    import rosdoc2_test_raises\n'
        'except ModuleNotFoundError as e:\n'
        '    raise ModuleNotFoundError("please install") from e\n'
        'try:\n'
        '    import rosdoc2_test_optional\n'
        'except ImportError:\n'
        '    rosdoc2_test_optional = None\n')
    assert mock_imports.unavailable_imports(str(source)) == [
        'rosdoc2_test_exits', 'rosdoc2_test_raises']


def test_mock_versions(monkeypatch):
    installed = importlib.metadata.version('pytest')
    # Restores the function which mock_versions() replaces.
    monkeypatch.setattr(importlib.metadata, 'version', importlib.metadata.version)
    mock_imports.mock_versions(['rosdoc2_test_mocked', 'pytest'])
    assert importlib.metadata.version('rosdoc2-test.Mocked') == '9999.0.0'
    assert importlib.metadata.version('pytest') == installed
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.version('rosdoc2_test_other')


def test_missing_own_modules(tmp_path):
    source = tmp_path / 'pkg'
    (source / 'sub').mkdir(parents=True)
    (source / '__init__.py').write_text('from pkg._absolute import *\n')
    (source / 'here.py').write_text('')
    (source / 'built.cpython-312-x86_64-linux-gnu.so').write_text('')
    (source / '_library.pyi').write_text('')  # only type hints
    (source / 'sub' / '__init__.py').write_text('from ._relative import name\n')
    (source / 'sub' / 'module.py').write_text(
        'import other.missing\n'
        'import pkg.here, pkg.built, pkg.sub.module\n'
        'from . import name\n'
        'from .. import name\n'
        'from ..here import name\n'
        'from .._parent import name\n'
        'from pkg.generated.deep import name\n'
        'package = "pkg"\n'
        'x = import_c_library("._library", package)\n'
        'try:\n'
        '    from pkg._optional import name\n'
        'except ImportError:\n'
        '    pass\n')
    assert mock_imports.missing_own_modules(str(source)) == [
        'pkg._absolute', 'pkg._library', 'pkg._parent', 'pkg.generated', 'pkg.sub._relative']


def test_missing_own_modules_imported_as_names(tmp_path):
    source = tmp_path / 'pkg'
    (source / 'sub').mkdir(parents=True)
    (source / '__init__.py').write_text(
        'from . import _native, here\n'
        'from pkg import _absolute\n'
        'from .here import imported\n'
        'assigned = 1\n'
        'def function():\n'
        '    pass\n'
        'try:\n'
        '    from . import _optional\n'
        'except ImportError:\n'
        '    _optional = None\n')
    (source / 'here.py').write_text(
        'from . import _other, assigned, function, imported, sub\n')
    (source / 'sub' / '__init__.py').write_text('from .unknown import *\n')
    (source / 'sub' / 'module.py').write_text('from . import from_star\n')
    assert mock_imports.missing_own_modules(str(source)) == [
        'pkg._absolute', 'pkg._native', 'pkg._other', 'pkg.sub.unknown']


def test_import_circular_modules(tmp_path, monkeypatch):
    source = tmp_path / 'rosdoc2_test_circular'
    source.mkdir()
    (source / '__init__.py').write_text('')
    # Importing 'a' first fails, as 'b' then needs a name which 'a' does not have yet.
    (source / 'a.py').write_text(
        'import rosdoc2_test_mocked\nfrom .b import B\nclass A:\n    pass\n')
    (source / 'b.py').write_text('class B:\n    pass\nfrom .a import A\n')
    (source / 'alone.py').write_text('from .a import A\nraise SystemExit(1)\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    assert mock_imports._circular_modules(str(source)) == [
        'rosdoc2_test_circular.a', 'rosdoc2_test_circular.b']
    with pytest.raises(ImportError):
        importlib.import_module('rosdoc2_test_circular.a')
    try:
        mock_imports.import_circular_modules(str(source), ['rosdoc2_test_mocked'])
        assert importlib.import_module('rosdoc2_test_circular.a').B.__name__ == 'B'
        assert 'rosdoc2_test_circular.alone' not in sys.modules
        assert 'rosdoc2_test_mocked' not in sys.modules
    finally:
        for name in [n for n in sys.modules if n.startswith('rosdoc2_test_circular')]:
            del sys.modules[name]


def test_find_own_share_directory(monkeypatch):
    class PackageNotFoundError(KeyError):
        pass

    def get_package_share_directory(name):
        if name != 'installed':
            raise PackageNotFoundError(name)
        return '/installed'

    index = types.ModuleType('ament_index_python')
    index.packages = types.ModuleType('ament_index_python.packages')
    index.packages.PackageNotFoundError = PackageNotFoundError
    index.packages.get_package_share_directory = get_package_share_directory
    monkeypatch.setitem(sys.modules, 'ament_index_python', index)
    monkeypatch.setitem(sys.modules, 'ament_index_python.packages', index.packages)
    mock_imports.find_own_share_directory('own', '/source/own')
    for module in (index, index.packages):
        assert module.get_package_share_directory('own') == '/source/own'
        assert module.get_package_share_directory('installed') == '/installed'
        with pytest.raises(PackageNotFoundError):
            module.get_package_share_directory('other')


def test_missing_submodules(tmp_path, monkeypatch):
    installed = tmp_path / 'installed'
    package = installed / 'rosdoc2_test_old'
    (package / 'sub').mkdir(parents=True)
    # A module without a file, as in six.moves.
    (package / '__init__.py').write_text(
        'import sys, types\n'
        'sys.modules[__name__ + ".dynamic"] = types.ModuleType("dynamic")\n')
    (package / 'here.py').write_text('')
    (package / 'sub' / '__init__.py').write_text('')
    (installed / 'rosdoc2_test_broken.py').write_text('raise SystemExit(1)\n')
    source = tmp_path / 'source' / 'pkg'
    source.mkdir(parents=True)
    (source / '__init__.py').write_text(
        'import os.path\n'
        'import rosdoc2_test_old.dynamic, rosdoc2_test_old.here, rosdoc2_test_old.here.deep\n'
        'import rosdoc2_test_broken.sub\n'
        'import rosdoc2_test_missing.sub\n'
        'import pkg.own_missing\n'
        'from rosdoc2_test_old import name\n'
        'from rosdoc2_test_old.new.deep import name\n'
        'from rosdoc2_test_old.sub.new import name\n'
        'try:\n'
        '    import rosdoc2_test_old.optional\n'
        'except ImportError:\n'
        '    pass\n')
    monkeypatch.syspath_prepend(str(installed))
    monkeypatch.syspath_prepend(str(source.parent))
    assert mock_imports.missing_submodules(str(source)) == [
        'rosdoc2_test_old.here.deep', 'rosdoc2_test_old.new', 'rosdoc2_test_old.sub.new']
    assert mock_imports.missing_submodules(str(source), ['rosdoc2_test_old']) == []


def test_dependencies_to_mock(tmp_path, monkeypatch):
    (tmp_path / 'rosdoc2_test_raises.py').write_text('raise RuntimeError("broken")\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    assert mock_imports.dependencies_to_mock(
        ['python3-yaml', 'rosdoc2-test-missing', 'rosdoc2_test_raises']
    ) == ['rosdoc2_test_missing', 'rosdoc2_test_raises']


def test_qt_dependencies_to_mock(monkeypatch):
    monkeypatch.setattr(mock_imports, 'is_available', lambda name, root: False)
    assert mock_imports.dependencies_to_mock(
        ['python3-pyqt5', 'python3-pyqt5.qtwebengine', 'python3-pyqt6', 'python3-pyqtgraph']
    ) == ['PyQt5', 'PyQt6', 'pyqtgraph']


def test_dependency_named_as_own_package(tmp_path, monkeypatch):
    source = tmp_path / 'rosdoc2_test_own'
    source.mkdir()
    (source / '__init__.py').write_text('from rosdoc2_test_own._compiled import name\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    assert mock_imports.dependencies_to_mock(
        ['rosdoc2_test_own', 'rosdoc2_test_missing'], str(source)) == ['rosdoc2_test_missing']
    assert mock_imports.missing_own_modules(str(source)) == ['rosdoc2_test_own._compiled']


def test_parse_failure():
    assert parse_failure(
        "autodoc: failed to import 'b' from module 'a'; the following exception was raised:\n"
        "ModuleNotFoundError: No module named 'x'") == (
        'a.b', "ModuleNotFoundError: No module named 'x'")
    assert parse_failure('something else') is None


def test_parse_wrapped_failure():
    # The exception as Sphinx 8 shows it, within the repr of a traceback list.
    assert parse_failure(
        "autodoc: failed to import module 'b' from module 'a'; the following exception was "
        "raised:\n['Traceback ...\\n', 'ImportError: (RuntimeError(\\'broken\\'), "
        "\\'Traceback ...\\')\\n']") == ('a.b', 'RuntimeError: broken')


def test_parse_missing_module_in_list():
    assert parse_failure(
        "autodoc: failed to import module 'b' from module 'a'; the following exception was "
        "raised:\n['Traceback ...\\n', '  File ...\\n', "
        '"ModuleNotFoundError: No module named \'x\'\\n"]') == (
            'a.b', "ModuleNotFoundError: No module named 'x'")


def test_parse_missing_attribute():
    # The module was imported. Only an attribute without a value was not found.
    traceback = (
        'Traceback (most recent call last):\n  File "importer.py", line 1, in safe_getattr\n'
        '    raise AttributeError(name) from exc\nAttributeError: label\n')
    for name in ("attribute 'C.label'", "'C.label'"):
        assert parse_failure(
            f"autodoc: failed to import {name} from module 'a'; the following exception was "
            f'raised:\n{traceback}') is None


def test_parse_module_attribute_error():
    # An AttributeError from running the module does leave it undocumented.
    assert parse_failure(
        "autodoc: failed to import module 'a'; the following exception was raised:\n"
        "['Traceback ...\\n', 'ImportError: (AttributeError(\"no \\'x\\'\"), "
        "\\'Traceback ...\\')\\n']")[0] == 'a'


def test_parse_class_of_failed_module():
    assert parse_failure(
        "autodoc: failed to import class 'C' from module 'a.b'; the following exception was "
        "raised:\nNo module named 'x'") == ('a.b', "ImportError: No module named 'x'")


def test_harden_mock_object():
    mock_imports.harden_mock_object()
    mock = None
    for name in ('sphinx.ext.autodoc._dynamic._mock', 'sphinx.ext.autodoc.mock'):
        try:
            mock = importlib.import_module(name).mock
            break
        except ImportError:
            pass
    with mock(['rosdoc2_test_mocked']):
        mocked = importlib.import_module('rosdoc2_test_mocked')

        class Subclass(mocked.Base, option=True):
            pass

        with mocked.context('PATH') as value:
            assert value is not None
        with pytest.raises(ValueError), mocked.context():
            raise ValueError()

        mocked.REGISTRY['key'] = 'value'
        del mocked.REGISTRY['key']
        assert mocked.Type | None is not None

        @mocked.define(option=True)
        class Decorated(mocked.Base):
            """A docstring."""

            value: int = mocked.field()
            later: 'Undefined' = None  # noqa: F821

        assert Decorated.__annotations__['value'] is int
        assert set(Decorated.__annotations__) == {'value', 'later'}
        # Still a mock, so that it accepts any arguments, and autodoc finds the class.
        assert Decorated(value=1) is not None
        assert Decorated.__sphinx_decorator_args__[0].__doc__ == 'A docstring.'
        assert int(-mocked.VALUE * 2 + mocked.OTHER) == 0
        assert not mocked.VALUE > 1
        assert not hasattr(mocked.decorator, '__wrapped__')
