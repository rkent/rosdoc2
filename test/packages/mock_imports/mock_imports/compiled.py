"""A module which needs a compiled part of its own package."""

from mock_imports._extension import compute


def use_extension():
    """Return what the compiled module computes."""
    return compute()
