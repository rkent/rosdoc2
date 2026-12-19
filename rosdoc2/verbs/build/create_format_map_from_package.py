# Copyright 2020 Open Source Robotics Foundation, Inc.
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

import os


def create_format_map_from_package(package):
    """Create a dictionary used in format strings using a package object."""
    return {
        # The packages whose tag files and intersphinx inventories are used. build_depends
        # too, so a library only listed as <build_depend> (header-only) keeps its links.
        'exec_depends': list(dict.fromkeys(
            [exec_depend.name for exec_depend in package.exec_depends]
            + [build_depend.name for build_depend in package.build_depends]
            + [doc_depend.name for doc_depend in package.doc_depends]
        )),
        'package_name': package.name,
        'package_version': package.version,
        'package_description': package.description,
        'package_directory': os.path.abspath(os.path.dirname(package.filename)),
        'package_build_type': package.get_build_type()
    }
