"""Imports modules that are neither installed nor declared in package.xml."""

from rosdoc2_test_folder.actions import RosdocTestAction
import rosdoc2_test_missing as missing

try:
    import rosdoc2_test_optional
except ImportError:
    rosdoc2_test_optional = None


class UsesMocks(missing.Base, option=True):
    """A class with a mocked base class."""


DEFAULT = missing.Type | None
SCALED = -missing.VALUE * 2 + int(missing.COUNT)
ACTION = RosdocTestAction
# Fails if the optional import was mocked instead of falling back.
assert rosdoc2_test_optional is None
