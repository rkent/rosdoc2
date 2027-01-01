# Copyright 2027 R. Kent James <kent@caspia.com>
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

"""Test which packages' cross reference files are used."""

import json
import re

from .test_builder import do_build_package

PACKAGE_XML = """<?xml version="1.0"?>
<package format="3">
  <name>tag_user</name>
  <version>0.0.0</version>
  <description>c++ package with dependencies of each type</description>
  <maintainer email="someone@example.com">Some One</maintainer>
  <license>Apache License 2.0</license>
  <buildtool_depend>ament_cmake</buildtool_depend>
  <depend>dep_all</depend>
  <build_depend>dep_build</build_depend>
  <exec_depend>dep_exec</exec_depend>
  <doc_depend>dep_doc</doc_depend>
  <test_depend>dep_test</test_depend>
  <export><build_type>ament_cmake</build_type></export>
</package>
"""


def test_tag_files_of_dependencies(tmp_path_factory):
    """Only the tag files of build, exec and doc dependencies are used."""
    # Not tmp_path, as its name has '/test', and headers below such a folder are ignored.
    tmp_path = tmp_path_factory.mktemp('tag_files')
    package_path = tmp_path / 'tag_user'
    include_path = package_path / 'include' / 'tag_user'
    include_path.mkdir(parents=True)
    (package_path / 'package.xml').write_text(PACKAGE_XML)
    (include_path / 'user.hpp').write_text('/// A class.\nclass User {};\n')

    for name in ['dep_all', 'dep_build', 'dep_exec', 'dep_doc', 'dep_test', 'not_a_dep']:
        cr_path = tmp_path / 'cross_references' / name
        cr_path.mkdir(parents=True)
        (cr_path / f'{name}.tag').write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<tagfile></tagfile>\n')
        (cr_path / f'{name}.tag.location.json').write_text(
            json.dumps({'relative_tag_root': 'generated/doxygen/html'}))

    do_build_package(package_path, tmp_path)

    doxyfile, = (tmp_path / 'build').rglob('Doxyfile.rosdoc2')
    used = re.findall(r'^TAGFILES \+= ".*/(\w+)\.tag=', doxyfile.read_text(), re.MULTILINE)
    assert sorted(used) == ['dep_all', 'dep_build', 'dep_doc', 'dep_exec']
