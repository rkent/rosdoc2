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
Read executables.yaml, which connects NoDL documents to the executables that start their nodes.

NoDL has no field for the executable that starts a node, so a package may put this file next to
its NoDL documents:

.. code-block:: yaml

   version: 1
   documents:
     talker.nodl.yaml:              # path of the document under the NoDL directory
       executables:
         - name: talker             # as for ros2 run
           node: /talker            # the node it starts with default arguments (optional)
           package: other_package   # only if the executable is in another package (optional)

Each value under ``documents`` is the ``executables`` block that the document itself would hold,
should NoDL gain one, so the file can later be merged into the documents.
"""

from typing import Any, Dict, List, Sequence, Tuple

from .summary import ExecutableRow

EXECUTABLES_FILE = 'executables.yaml'
EXECUTABLES_VERSION = 1


def parse_executables(
    data: Any, found: Sequence[str], loaded: Sequence[str]
) -> Tuple[Dict[str, Tuple[ExecutableRow, ...]], List[str]]:
    """
    Return the executables of each document, and a warning for each problem found.

    Anything that is not understood is skipped with a warning, so that a mistake in the file
    does not stop the documentation from being built. Unknown keys are ignored, so that later
    versions of the format can add fields.

    :param data: the parsed contents of executables.yaml.
    :param found: paths, under the NoDL directory, of all NoDL documents found.
    :param loaded: the paths in found of the documents that were loaded. Entries for the
        other documents are ignored without a warning, since those were already reported.
    :return: (executables by document path, warnings)
    """
    if not isinstance(data, dict):
        return {}, [f'expected a mapping, found {type(data).__name__}']
    version = data.get('version')
    if version != EXECUTABLES_VERSION:
        return {}, [f'unsupported version {version!r}, expected {EXECUTABLES_VERSION}']
    entries = data.get('documents') or {}
    if not isinstance(entries, dict):
        return {}, [f"expected 'documents' to be a mapping, found {type(entries).__name__}"]

    result: Dict[str, Tuple[ExecutableRow, ...]] = {}
    warnings: List[str] = []
    for document, block in entries.items():
        if document not in found:
            warnings.append(f"'{document}' is not a NoDL document in this directory")
            continue
        if document not in loaded:
            continue
        executables = block.get('executables') if isinstance(block, dict) else None
        if not isinstance(executables, list):
            warnings.append(f"'{document}': expected an 'executables' list")
            continue
        rows = []
        for number, entry in enumerate(executables, start=1):
            row = _parse_entry(entry)
            if isinstance(row, str):
                warnings.append(f"'{document}': executable {number}: {row}")
            else:
                rows.append(row)
        if rows:
            result[document] = tuple(rows)
    return result, warnings


def _parse_entry(entry: Any):
    """Return an ExecutableRow, or a string describing why entry is not one."""
    if not isinstance(entry, dict):
        return f'expected a mapping, found {type(entry).__name__}'
    values = {}
    for key in ('name', 'node', 'package'):
        value = entry.get(key, '')
        if not isinstance(value, str):
            return f"expected '{key}' to be a string, found {type(value).__name__}"
        values[key] = value.strip()
    if not values['name']:
        return "'name' is required"
    return ExecutableRow(**values)
