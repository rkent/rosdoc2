"""Cannot be imported whatever is mocked."""

raise RuntimeError('deliberately broken')


def never_documented():
    """Is not reachable."""
