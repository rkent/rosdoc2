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
has entries. Each entry in a table is a row of short cells (name, type, and so on), then a row
holding its description across the full width of the table. A column that no row fills in is
dropped, except Name and Type.

NoDL descriptions are plain text, not markup, since other NoDL consumers render them too. All
text taken from a NoDL document is therefore escaped, so that nothing in it is interpreted as rst.
"""

from dataclasses import dataclass
import re
import string
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from docutils.utils import column_width

from .summary import ComponentRow, ExecutableRow, NodeSummary, ParameterRow

INDENT = '   '

# Class of the generated tables, used by TABLE_STYLE.
TABLE_CLASS = 'nodl-table'

# Styles for the generated tables, for sphinx_rtd_theme:
# - The theme does not wrap text in table cells, which pushes long text out of view. Allow
#   wrapping, except in the first column of a row of short cells, which holds names.
# - Each entry is a shaded row of short cells under a heavy rule, then a plain description row
#   with no rule between the two, so that it is clear which description belongs to which entry.
#   This replaces the theme's alternating row colors, which would alternate within an entry.
#   Description rows are the cells that span columns.
# This is added to each generated page, rather than to the Sphinx configuration, so that it does
# not depend on the user's conf.py. Builders other than html ignore it.
TABLE_STYLE = f"""\
.. raw:: html

   <style>
     .wy-table-responsive table.{TABLE_CLASS} td,
     .wy-table-responsive table.{TABLE_CLASS} th {{ white-space: normal; }}
     .wy-table-responsive table.{TABLE_CLASS} td:first-child:not([colspan]) {{
       white-space: nowrap; }}
     .wy-table-responsive table.{TABLE_CLASS} tbody tr:not(:has(td[colspan])) td {{
       background-color: #f3f6f6 !important; border-top: 2px solid #9aa5ab; }}
     .wy-table-responsive table.{TABLE_CLASS} td[colspan] {{
       border-top: none; background-color: #fff !important; }}
     .wy-table-responsive table.{TABLE_CLASS} td[colspan] > :last-child {{
       margin-bottom: 0 !important; }}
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
    return f'{title}\n{char * column_width(title)}'


def indent(text: str, prefix: str) -> str:
    """Indent every non-empty line of text with prefix."""
    return '\n'.join(prefix + line if line else '' for line in text.split('\n'))


# --------------------------------
# Tables
# --------------------------------

# A cell is a list of rst blocks, separated by blank lines when rendered: escaped paragraphs,
# bullet lists from bullet_list(), or a literal from code_cell(). An empty list is an empty cell.
Cell = List[str]

# Text in description rows wraps at the width of the table's short cells, or at this width if
# that is narrower. This and MAX_COLUMN_WIDTH only shape the rst source, since the tables are
# rendered with widths: auto.
MIN_DESCRIPTION_WIDTH = 72

# Text in a column of short cells that wraps (see Column.wrap) wraps at this width.
MAX_COLUMN_WIDTH = 40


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
    """
    One column of short cells: its heading, and how a row fills its cell.

    :param always: show the column even when no row fills it in.
    :param wrap: wrap the cell's text. Literals do not wrap, so that each stays on one line.
    """

    header: str
    cell: Callable[[object], Cell]
    always: bool = False
    wrap: bool = False


@dataclass(frozen=True)
class Table:
    """The columns of short cells of a table, and how a row fills its description."""

    columns: Tuple[Column, ...]
    description: Callable[[object], Cell]


def _wrap_line(text: str, width: int, prefix: str = '') -> List[str]:
    """
    Wrap escaped text at spaces to width display columns.

    The first line starts with prefix and the others with as many spaces. A word wider than
    width gets a line of its own.
    """
    lines = []
    words: List[str] = []
    for word in text.split(' '):
        if words and column_width(prefix + ' '.join(words + [word])) > width:
            lines.append(' '.join(words))
            words = []
        words.append(word)
    lines.append(' '.join(words))
    return [(prefix if number == 0 else ' ' * len(prefix)) + line
            for number, line in enumerate(lines)]


def _cell_lines(cell: Cell, width: Optional[int]) -> List[str]:
    """Return the lines of a cell, with blocks wrapped to width unless width is None."""
    lines = []
    for block in cell:
        if lines:
            lines.append('')
        for line in block.split('\n'):
            if width is None:
                lines.append(line)
            elif line.startswith('* '):
                lines.extend(_wrap_line(line[2:], width, prefix='* '))
            else:
                lines.extend(_wrap_line(line, width))
    return lines


def _widest(lines: Sequence[str]) -> int:
    return max((column_width(line) for line in lines), default=0)


def _widest_word(cell: Cell) -> int:
    """Return the display width of the widest word of a cell, with a bullet's prefix."""
    words = [word for block in cell for line in block.split('\n')
             for word in (line[2:] if line.startswith('* ') else line).split(' ')]
    return max((column_width(word) for word in words), default=0) + 2


def grid_table(table: Table, rows: Sequence[object]) -> str:
    """
    Return a grid table of rows: for each row, its short cells, then its description if any.

    The description cell spans all columns. Only columns that have content are shown.
    """
    short_cells = [[column.cell(row) for column in table.columns] for row in rows]
    shown = [index for index, column in enumerate(table.columns)
             if column.always or any(cells[index] for cells in short_cells)]
    columns = [table.columns[index] for index in shown]
    headers = [[escape(column.header)] for column in columns]
    short_cells = [[cells[index] for index in shown] for cells in short_cells]
    descriptions = [table.description(row) for row in rows]

    # A column is as wide as its widest line, but text that wraps only sets the width up to
    # MAX_COLUMN_WIDTH, or up to its widest word if that is wider.
    widths = []
    for number, column in enumerate(columns):
        cells = [headers[number]] + [cells[number] for cells in short_cells]
        if column.wrap:
            natural = _widest([line for cell in cells for line in _cell_lines(cell, None)])
            widths.append(max(min(natural, MAX_COLUMN_WIDTH),
                              max(_widest_word(cell) for cell in cells)))
        else:
            widths.append(max(_widest(_cell_lines(cell, None)) for cell in cells))
    # The description spans the columns and the ' | ' separators between them.
    span = sum(widths) + 3 * (len(widths) - 1)
    needed = max([MIN_DESCRIPTION_WIDTH] + [_widest_word(cell) for cell in descriptions])
    if span < needed:
        widths[-1] += needed - span
        span = needed

    def pad(line: str, width: int) -> str:
        return line + ' ' * (width - column_width(line))

    def border(char: str) -> str:
        return '+' + '+'.join(char * (width + 2) for width in widths) + '+'

    def short_row(cells: Sequence[Cell]) -> List[str]:
        wrapped = [_cell_lines(cell, width if column.wrap else None)
                   for cell, width, column in zip(cells, widths, columns)]
        height = max(1, *(len(lines) for lines in wrapped))
        return ['| ' + ' | '.join(pad(lines[line] if line < len(lines) else '', width)
                                  for lines, width in zip(wrapped, widths)) + ' |'
                for line in range(height)]

    lines = [border('-'), *short_row(headers), border('=')]
    for cells, description in zip(short_cells, descriptions):
        lines.extend(short_row(cells))
        lines.append(border('-'))
        if description:
            # The description row starts with a blank line. The parser looks for the borders of
            # a cell by following '|' down from each '+' in the row's top border, so a '|' in
            # the first line of text, below a column boundary, could be taken as a border.
            description_lines = [''] + _cell_lines(description, span)
            lines.extend('| ' + pad(line, span) + ' |' for line in description_lines)
            lines.append(border('-'))
    # widths: auto lets the browser size the columns, rather than the rst source widths.
    directive = ['.. table::', INDENT + f':class: {TABLE_CLASS}', INDENT + ':widths: auto', '']
    return '\n'.join(directive + [INDENT + line for line in lines])


PARAMETER_TABLE = Table(
    columns=(
        Column('Name', lambda row: code_cell(row.name), always=True),
        Column('Type', lambda row: code_cell(row.type), always=True),
        Column('Default', lambda row: code_cell(row.default)),
        Column('Read-only', lambda row: paragraphs(row.read_only), wrap=True),
    ),
    description=parameter_description_cell,
)

ENDPOINT_TABLE = Table(
    columns=(
        Column('Name', lambda row: code_cell(row.name), always=True),
        Column('Type', lambda row: code_cell(row.type), always=True),
        Column('QoS', lambda row: paragraphs(row.qos), wrap=True),
    ),
    description=lambda row: paragraphs(row.description),
)

ACTION_TABLE = Table(
    columns=(
        Column('Name', lambda row: code_cell(row.name), always=True),
        Column('Type', lambda row: code_cell(row.type), always=True),
    ),
    description=lambda row: paragraphs(row.description),
)

# Order is the order a reader meets the node: what it is configured with, then what it talks to.
CATEGORIES: Tuple[Tuple[str, str, Table], ...] = (
    ('Parameters', 'parameters', PARAMETER_TABLE),
    ('Publishers', 'publishers', ENDPOINT_TABLE),
    ('Subscriptions', 'subscriptions', ENDPOINT_TABLE),
    ('Service Servers', 'service_servers', ENDPOINT_TABLE),
    ('Service Clients', 'service_clients', ENDPOINT_TABLE),
    ('Action Servers', 'action_servers', ACTION_TABLE),
    ('Action Clients', 'action_clients', ACTION_TABLE),
)


# --------------------------------
# Pages
# --------------------------------


def run_command(row: ExecutableRow, package: str) -> str:
    """Return the command that runs an executable, as a literal."""
    return literal(f'ros2 run {row.package or package} {row.name}')


def started_by(executables: Sequence[ExecutableRow], package: str) -> str:
    """Return a paragraph, or a list, naming the executables that start a node."""
    items = [run_command(row, package) + (f', as node {literal(row.node)}' if row.node else '')
             for row in executables]
    if len(items) == 1:
        return f'Started by {items[0]}.'
    return 'Started by:\n\n' + '\n'.join(f'* {item}' for item in items)


def loaded_from(components: Sequence[ComponentRow], package: str) -> str:
    """Return a paragraph, or a list, naming the component classes that create a node."""
    items = [literal(f'ros2 component load <container> {package} {row.cls}')
             + (f', as node {literal(row.node)}' if row.node else '')
             for row in components]
    if len(items) == 1:
        return f'Created by loading a component: {items[0]}.'
    return 'Created by loading a component:\n\n' + '\n'.join(f'* {item}' for item in items)


def render_node_page(title: str, summary: NodeSummary, source: str = '',
                     package: str = '', note: str = '') -> str:
    """
    Return an rst page documenting one node's interface.

    :param title: the page title, usually the NoDL document name.
    :param summary: the node's interface.
    :param source: path of the NoDL document, named in a comment for readers of the rst.
    :param package: the package of the document, which runs the executables that name no
        package of their own.
    :param note: text shown in a note under the title, such as where the document came from.
    """
    blocks = []
    if source:
        blocks.append(f'.. Generated by rosdoc2 from the NoDL document {source}')
    blocks.append(heading(title, '='))
    if note:
        blocks.append('.. note::\n\n' + indent('\n\n'.join(paragraphs(note)), INDENT))
    if any(getattr(summary, field) for _, field, _ in CATEGORIES):
        blocks.append(TABLE_STYLE)
    if summary.executables:
        blocks.append(started_by(summary.executables, package))
    if summary.components:
        blocks.append(loaded_from(summary.components, package))
    blocks.extend(paragraphs(summary.description))
    if summary.includes:
        note = 'This interface includes:\n\n' + '\n'.join(
            f'* {literal(ref)}' for ref in summary.includes)
        blocks.append('.. note::\n\n' + indent(note, INDENT))
    for category_title, field, table in CATEGORIES:
        rows = getattr(summary, field)
        if rows:
            blocks.append(heading(category_title, '-'))
            blocks.append(grid_table(table, rows))
    return '\n\n'.join(blocks) + '\n'


# Directory, relative to the index, of the pages of executables that start several nodes.
EXECUTABLES_DIR = '_executables'

INDEX_COMMENT = '.. Generated by rosdoc2 from the NoDL documents of this package.'


def toctree(entries: Sequence[Tuple[str, str]], caption: str = '') -> str:
    """
    Return a toctree of (label, docname) entries, listing only the docname if label is empty.

    The label replaces the title of the page in the toctree. Sphinx reads it as plain text.
    """
    lines = ['.. toctree::', INDENT + ':maxdepth: 1']
    if caption:
        lines.append(INDENT + f':caption: {caption}')
    lines.append('')
    lines += [INDENT + (f'{label} <{docname}>' if label else docname)
              for label, docname in entries]
    return '\n'.join(lines)


def render_index(title: str, nodes: Sequence[Tuple[str, Tuple[ExecutableRow, ...]]],
                 package: str = '') -> Dict[str, str]:
    """
    Return the index page, and a page for each executable that starts several nodes.

    If no node names an executable, the index lists the node pages. Otherwise it lists the
    executables: one that starts a single node links to that node's page, and one that starts
    several links to a page of its own listing them. Nodes that no executable starts are listed
    after the executables. The toctrees are visible, so the entries are also listed under the
    index wherever it appears in another toctree, such as the package's main page.

    :param title: the page title.
    :param nodes: (docname, executables) of each node page, where docname is the page's path
        relative to the index, without the .rst suffix.
    :param package: the package of the documents, which runs the executables that name no
        package of their own.
    :return: rst text by docname relative to the index: 'index', and the executable pages.
    """
    if not any(executables for _, executables in nodes):
        return {'index': '\n\n'.join(
            [INDEX_COMMENT, heading(title, '='),
             toctree([('', docname) for docname, _ in nodes])]) + '\n'}

    # The nodes each executable starts, in the order of their documents.
    started: Dict[Tuple[str, str], List[Tuple[str, ExecutableRow]]] = {}
    for docname, executables in nodes:
        for row in executables:
            started.setdefault((row.package or package, row.name), []).append((docname, row))

    pages = {}
    entries = []
    for (exe_package, name), runs in sorted(started.items(), key=lambda item: item[0][::-1]):
        label = name if exe_package == package else f'{name} ({exe_package})'
        if len(runs) == 1:
            entries.append((label, runs[0][0]))
            continue
        page = f'{EXECUTABLES_DIR}/{name}' if exe_package == package \
            else f'{EXECUTABLES_DIR}/{exe_package}.{name}'
        pages[page] = '\n\n'.join([
            INDEX_COMMENT,
            heading(label, '='),
            f'Run with {run_command(runs[0][1], package)}. It starts these nodes:',
            # Node pages are in the directory above this page.
            toctree([(row.node, '../' + docname) for docname, row in runs]),
        ]) + '\n'
        entries.append((label, page))

    blocks = [INDEX_COMMENT, heading(title, '='), toctree(entries, caption='Executables')]
    others = [docname for docname, executables in nodes if not executables]
    if others:
        blocks.append(toctree([('', docname) for docname in others], caption='Other nodes'))
    pages['index'] = '\n\n'.join(blocks) + '\n'
    return pages
