"""Tests of finding the Python packages which a ROS package installs."""

from rosdoc2.verbs.build.python_packages import cmake_python_packages
from rosdoc2.verbs.build.python_packages import find_python_source
from rosdoc2.verbs.build.python_packages import setup_py_packages


def add_packages(root, *paths):
    for path in paths:
        (root / path).mkdir(parents=True)
        (root / path / '__init__.py').write_text('')


def test_cmake_python_packages(tmp_path):
    add_packages(tmp_path, 'one', 'python/two', 'test/helpers')
    (tmp_path / 'CMakeLists.txt').write_text(
        'project(one VERSION 1.0)\n'
        'set(second "two")\n'
        '# ament_python_install_package(commented_out)\n'
        'ament_python_install_package(${PROJECT_NAME} SCRIPTS_DESTINATION lib/x)\n'
        'ament_python_install_package(${second}\n  PACKAGE_DIR python/${second})\n'
        'ament_python_install_package(helpers PACKAGE_DIR test/helpers)\n'
        'ament_python_install_package(made PACKAGE_DIR ${CMAKE_CURRENT_BINARY_DIR}/made)\n')
    assert cmake_python_packages(str(tmp_path)) == [
        str(tmp_path / 'one'), str(tmp_path / 'python' / 'two')]


def test_cmake_project_name_set_by_package(tmp_path):
    add_packages(tmp_path, 'msgs_py')
    (tmp_path / 'CMakeLists.txt').write_text(
        'set(PROJECT_NAME msgs)\nproject(${PROJECT_NAME})\n'
        'ament_python_install_package(${PROJECT_NAME}_py)\n')
    assert cmake_python_packages(str(tmp_path)) == [str(tmp_path / 'msgs_py')]


def test_setup_py_literal(tmp_path):
    add_packages(tmp_path, 'src/other', 'src/other/sub')
    (tmp_path / 'setup.py').write_text(
        'raise RuntimeError("must not be run")\n'
        'name = "other"\n'
        'setup(packages=[name, name + ".sub"], package_dir={"": "src"}, version=get())\n')
    assert setup_py_packages(str(tmp_path)) == [str(tmp_path / 'src' / 'other')]
    assert find_python_source(str(tmp_path), 'pkg') == str(tmp_path / 'src' / 'other')


def test_setup_py_find_packages(tmp_path):
    add_packages(tmp_path, 'other', 'test', 'extra')
    (tmp_path / 'setup.py').write_text(
        'import setuptools\n'
        'setuptools.setup(packages=setuptools.find_packages(exclude=["extra"]))\n')
    assert setup_py_packages(str(tmp_path)) == [str(tmp_path / 'other')]


def test_setup_py_not_static(tmp_path):
    add_packages(tmp_path, 'other')
    (tmp_path / 'setup.py').write_text('setup(packages=compute())\n')
    assert setup_py_packages(str(tmp_path)) == []


def test_find_python_source(tmp_path):
    add_packages(tmp_path, 'one', 'two', 'src/pkg')
    (tmp_path / 'setup.py').write_text('setup(packages=["one", "two"])\n')
    # The package's own name is preferred, and there is no guessing between others.
    assert find_python_source(str(tmp_path), 'pkg') == str(tmp_path / 'src' / 'pkg')
    assert find_python_source(str(tmp_path), 'neither') is None
