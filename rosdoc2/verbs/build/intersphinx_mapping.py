# Copyright 2027 Open Source Robotics Foundation, Inc.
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

"""Choose where Sphinx looks for the inventories of a package's dependencies."""

import os


def create_intersphinx_mapping(base_url, inventory_files, remote_packages):
    """
    Create the intersphinx mapping for the dependencies of a package.

    :param str base_url: URL under which the documentation of each package is hosted
    :param dict inventory_files: local inventories, from collect_inventory_files()
    :param remote_packages: names of packages whose documentation may be at base_url, used
        for those without a local inventory
    :return: dictionary in the format of Sphinx's intersphinx_mapping
    """
    base_url = base_url.rstrip('/')
    mapping = {}
    for name, inventory in inventory_files.items():
        relative_root = inventory['location_data']['relative_root']
        # Sphinx tries these in order, where None is the objects.inv at the URL.
        mapping[name] = (
            f'{base_url}/{name}/{relative_root}',
            (os.path.abspath(inventory['inventory_file']), None))
    for name in sorted(remote_packages):
        if name not in mapping:
            # The Sphinx output is at the package's root unless configured otherwise.
            mapping[name] = (f'{base_url}/{name}/', None)
    return mapping
