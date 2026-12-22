"""Layout direction helpers.

The interface is left-to-right. Code uses D.START / D.END (instead of "left" / "right")
so that the side of every widget is defined in one place.
"""


class _Dir:
    START = "left"; END = "right"
    A_START = "w"; A_END = "e"
    JUSTIFY = "left"; JUSTIFY_END = "right"
    LTR = True

    def col(self, i, n):
        """Grid column for the i-th logical column (0 = first from the start of the line)."""
        return i

    def pad(self, a, b):
        """(start side, end side) spacing as a padx tuple."""
        return (b, a)


D = _Dir()
