"""
Sphinx extension reporting the modules autodoc could not import.

Autodoc only warns, leaving an empty page. This adds a note to such pages and lists the
modules at the end of the build.
"""

import logging
import re

from docutils import nodes
from sphinx.util import logging as sphinx_logging

logger = sphinx_logging.getLogger(__name__)

_FAILURE = re.compile(r"autodoc: failed to import (?:(\w+) )?'([^']+)'(?: from module '([^']+)')?")
# Sphinx wraps the original exception: "ImportError: (KeyError('x'), 'Traceback ...')".
_WRAPPED = re.compile(r"""ImportError: \((\w+)\((['"])(.*?)\2\),""")
_EXCEPTION = re.compile(
    r"""(?:^|, ['"])((?:\w+\.)*[A-Z]\w*(?:Error|Exception|NotFound): .*)$""", re.MULTILINE)


def parse_failure(message):
    """
    Return the module name and reason from an autodoc warning, or None.

    autodoc gives the same warning when a module imports but one of its members cannot be
    found, such as a class attribute which has an annotation and no value. That is None.
    """
    match = _FAILURE.search(message)
    if not match:
        return None
    object_type, name, module = match.groups()
    if module and object_type not in (None, 'module'):
        name = module  # A class or function, documented by name, whose module failed.
    elif module:
        name = f'{module}.{name}'
    # Some Sphinx versions give the traceback as the repr of a list of strings.
    message = message.replace('\\n', '\n').replace("\\'", "'")
    wrapped = _WRAPPED.search(message)
    errors = _EXCEPTION.findall(message)
    # autodoc raises errors from importing a module again as ImportError.
    if errors and errors[-1].startswith('AttributeError: ') and 'ImportError: ' not in message:
        return None
    # The message alone is given, without its type, when the error is an ImportError.
    raised = message.partition('exception was raised:\n')[2].strip()
    if 'executes module level statement' in message:
        reason = 'The module exits when it is imported.'
    elif wrapped:
        reason = f'{wrapped.group(1)}: {wrapped.group(3)}'
    elif errors:
        reason = errors[-1]
    elif raised and not raised.startswith(('Traceback', '[')):
        reason = f'ImportError: {raised.splitlines()[0]}'
    else:
        reason = ''
    return name, reason[:300]


def _install_recorder(app):
    """Watch log records as they are made, while the current document is still known."""
    original_factory = logging.getLogRecordFactory()
    app.rosdoc2_import_failures = {}

    def factory(*args, **kwargs):
        record = original_factory(*args, **kwargs)
        if record.name.startswith('sphinx.') and 'failed to import' in str(record.msg):
            try:
                failure = parse_failure(record.getMessage())
                docname = app.env.current_document.docname
            except Exception:  # noqa: B902
                failure = None
            if failure:
                app.rosdoc2_import_failures[failure[0]] = (docname, failure[1])
        return record

    logging.setLogRecordFactory(factory)
    app.rosdoc2_original_factory = original_factory


def _add_notes(app, doctree):
    docname = app.env.current_document.docname
    for name, (failed_docname, reason) in app.rosdoc2_import_failures.items():
        if failed_docname != docname or not doctree.children:
            continue
        text = (
            f"The module '{name}' could not be imported when this documentation was built, "
            f'so its contents are missing. {reason}')
        note = nodes.warning('', nodes.paragraph(text, text))
        section = doctree.children[0]
        if isinstance(section, nodes.section):
            section.append(note)
        else:
            doctree.append(note)


def _summarize(app, exception):
    logging.setLogRecordFactory(app.rosdoc2_original_factory)
    failures = app.rosdoc2_import_failures
    if failures:
        lines = [f'  {name}: {reason}' for name, (_, reason) in sorted(failures.items())]
        logger.info(
            f'[rosdoc2] *** Warning *** {len(failures)} module(s) could not be imported and '
            'have no API documentation:\n' + '\n'.join(lines))


def setup(app):
    """Register the extension."""
    app.connect('builder-inited', _install_recorder)
    app.connect('doctree-read', _add_notes)
    app.connect('build-finished', _summarize)
    return {'parallel_read_safe': False, 'parallel_write_safe': True}
