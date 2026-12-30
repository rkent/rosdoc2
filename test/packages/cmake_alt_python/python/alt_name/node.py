"""A module in a Python package which is not named after the ROS package."""


class Item:
    """A class with an attribute which has no value."""

    label: str

    def show(self) -> str:
        """Return the label."""
        return self.label
