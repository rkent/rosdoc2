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
Render NodeSummary objects as reStructuredText.

The layout follows the nodl_docgen ``nodl-node`` directive: a section per node holding its
description, a note naming the documents it includes, and a table per interface category that
has entries. A column that no row fills in is dropped, except Name and Type.

NoDL descriptions are plain text, not markup, since other NoDL consumers render them too. All
text taken from a NoDL document is therefore escaped, so that nothing in it is interpreted as rst.
"""

from dataclasses import dataclass
import re
import string
from typing import Callable, List, Sequence, Tuple

from .summary import NodeSummary, ParameterRow

INDENT = '   '

# Class of the generated tables, used by TABLE_STYLE.
TABLE_CLASS = 'nodl-table'

# The sphinx_rtd_theme does not wrap text in table cells, which pushes long descriptions out of
# view. Allow wrapping in the generated tables, except in the first column, which holds names.
# This is added to each generated page, rather than to the Sphinx configuration, so that it does
# not depend on the user's conf.py. Builders other than html ignore it.
TABLE_STYLE = f"""\
.. raw:: html

   <style>
     .wy-table-responsive table.{TABLE_CLASS} td,
     .wy-table-responsive table.{TABLE_CLASS} th {{ white-space: normal; }}
     .wy-table-responsive table.{TABLE_CLASS} td:first-child {{ white-space: nowrap; }}
   </style>"""

# Every ASCII punctuation character is escaped in prose. In rst a backslash followed by any
# non-whitespace character is that character, so this is always safe, and it is simpler to get
# right than tracking which characters start inline markup or block constructs in which positions.
_ESCAPE_TABLE = {ord(char): '\\' + char for char in string.punctuation}


def escape(text: str) -> str:
    """Escape text so rst renders it as is, collapsing whitespace (including newlines)."""
    return ' '.join(text.split()).translate(_ESCAPE_TABLE)


def literal(text: str) -> str:
    """Return text as an inline literal, or as escaped text if a literal cannot hold it."""
    text = ' '.join(text.split())
    if not text:
        return ''
    if '`' in text or text.endswith('\\'):
        return escape(text)
    return f'``{text}``'


def paragraphs(text: str) -> List[str]:
    """Split text into escaped paragraphs at blank lines."""
    return [escape(block) for block in re.split(r'\n\s*\n', text.strip()) if block.strip()]


def bullet_list(items: Sequence[str]) -> str:
    """Return escaped items as an rst bullet list."""
    return '\n'.join(f'* {escape(item)}' for item in items)


def heading(title: str, char: str) -> str:
    """Return an escaped section title with its underline."""
    title = escape(title)
    return f'{title}\n{char * len(title)}'


def indent(text: str, prefix: str) -> str:
    """Indent every non-empty line of text with prefix."""
    return '\n'.join(prefix + line if line else '' for line in text.split('\n'))


# --------------------------------
# Tables
# --------------------------------

# A cell is a list of rst blocks, separated by blank lines when rendered. An empty list is an
# empty cell.
Cell = List[str]


def code_cell(text: str) -> Cell:
    """Return a cell holding one literal, for a name, a type, or a value."""
    value = literal(text)
    return [value] if value else []


def parameter_description_cell(row: ParameterRow) -> Cell:
    """Return a parameter's prose, its validator constraints as a list, and prose constraints."""
    return [
        *paragraphs(row.description),
        *([bullet_list(row.constraints)] if row.constraints else []),
        *paragraphs(row.additional_constraints),
    ]


@dataclass(frozen=True)
class Column:
    """One table column: its heading, and how a row fills its cell."""

    header: str
    cell: Callable[[object], Cell]
    always: bool = False


def list_table(columns: Sequence[Column], rows: Sequence[object]) -> str:
    """Return a list-table of rows, with one column per entry in columns that has content."""
    cells = [[column.cell(row) for column in columns] for row in rows]
    shown = [index for index, column in enumerate(columns)
             if column.always or any(row[index] for row in cells)]

    lines = ['.. list-table::', INDENT + ':header-rows: 1', INDENT + f':class: {TABLE_CLASS}', '']
    table_rows = [[[escape(columns[index].header)] for index in shown]]
    table_rows += [[row[index] for index in shown] for row in cells]
    for table_row in table_rows:
        for column_number, cell in enumerate(table_row):
            marker = '* - ' if column_number == 0 else '  - '
            content = '\n\n'.join(cell)
            if not content:
                lines.append(INDENT + marker.rstrip())
                continue
            content_lines = indent(content, ' ' * len(marker)).split('\n')
            lines.append(INDENT + marker + content_lines[0][len(marker):])
            lines.extend(INDENT + line if line else '' for line in content_lines[1:])
    return '\n'.join(lines)


PARAMETER_COLUMNS = (
    Column('Name', lambda row: code_cell(row.name), always=True),
    Column('Type', lambda row: code_cell(row.type), always=True),
    Column('Default', lambda row: code_cell(row.default)),
    Column('Read-only', lambda row: paragraphs(row.read_only)),
    Column('Description', parameter_description_cell),
)

ENDPOINT_COLUMNS = (
    Column('Name', lambda row: code_cell(row.name), always=True),
    Column('Type', lambda row: code_cell(row.type), always=True),
    Column('QoS', lambda row: paragraphs(row.qos)),
    Column('Description', lambda row: paragraphs(row.description)),
)

ACTION_COLUMNS = (
    Column('Name', lambda row: code_cell(row.name), always=True),
    Column('Type', lambda row: code_cell(row.type), always=True),
    Column('Description', lambda row: paragraphs(row.description)),
)

# Order is the order a reader meets the node: what it is configured with, then what it talks to.
CATEGORIES: Tuple[Tuple[str, str, Tuple[Column, ...]], ...] = (
    ('Parameters', 'parameters', PARAMETER_COLUMNS),
    ('Publishers', 'publishers', ENDPOINT_COLUMNS),
    ('Subscriptions', 'subscriptions', ENDPOINT_COLUMNS),
    ('Service Servers', 'service_servers', ENDPOINT_COLUMNS),
    ('Service Clients', 'service_clients', ENDPOINT_COLUMNS),
    ('Action Servers', 'action_servers', ACTION_COLUMNS),
    ('Action Clients', 'action_clients', ACTION_COLUMNS),
)


# --------------------------------
# Pages
# --------------------------------


def render_node_page(title: str, summary: NodeSummary, source: str = '') -> str:
    """
    Return an rst page documenting one node's interface.

    :param title: the page title, usually the NoDL document name.
    :param summary: the node's interface.
    :param source: path of the NoDL document, named in a comment for readers of the rst.
    """
    blocks = []
    if source:
        blocks.append(f'.. Generated by rosdoc2 from the NoDL document {source}')
    blocks.append(heading(title, '='))
    if any(getattr(summary, field) for _, field, _ in CATEGORIES):
        blocks.append(TABLE_STYLE)
    blocks.extend(paragraphs(summary.description))
    if summary.includes:
        note = 'This interface includes:\n\n' + '\n'.join(
            f'* {literal(ref)}' for ref in summary.includes)
        blocks.append('.. note::\n\n' + indent(note, INDENT))
    for category_title, field, columns in CATEGORIES:
        rows = getattr(summary, field)
        if rows:
            blocks.append(heading(category_title, '-'))
            blocks.append(list_table(columns, rows))
    return '\n\n'.join(blocks) + '\n'


def first_paragraph(text: str) -> str:
    """Return the first paragraph of text, which in NoDL descriptions is usually a summary line."""
    blocks = [block for block in re.split(r'\n\s*\n', text.strip()) if block.strip()]
    return blocks[0] if blocks else ''


def render_index(title: str, nodes: Sequence[Tuple[str, NodeSummary]]) -> str:
    """
    Return an rst index page listing nodes, with the first paragraph of each description.

    :param title: the page title.
    :param nodes: (docname, summary) for each node, where docname is the node page's path
        relative to the index, without the .rst suffix.
    """
    rows = [(docname, first_paragraph(summary.description)) for docname, summary in nodes]
    columns = (
        Column('Node', lambda row: [f':doc:`{row[0]}`'], always=True),
        Column('Description', lambda row: [escape(row[1])] if row[1] else []),
    )
    toctree = '.. toctree::\n' + INDENT + ':hidden:\n\n' + '\n'.join(
        INDENT + docname for docname, _ in nodes)
    blocks = [
        '.. Generated by rosdoc2 from the NoDL documents of this package.',
        heading(title, '='),
        TABLE_STYLE,
        list_table(columns, rows),
        toctree,
    ]
    return '\n\n'.join(blocks) + '\n'
