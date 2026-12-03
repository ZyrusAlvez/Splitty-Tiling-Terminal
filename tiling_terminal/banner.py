"""The banner a new window opens with: the hardware summary.

It is laid out for the pane's size, so nothing ever wraps: the summary comes
in a full and a compact form, and the fullest that fits is used.

No GTK here, so the layout can be tested on its own.
"""

import re

ESCAPE = re.compile(r'\x1b\[[0-9;]*m')
RESET = '\x1b[0m'


def width(line):
    """Columns a line takes on screen, colour codes left out."""
    return len(ESCAPE.sub('', line))


class Block:
    """Some lines of text and the space they take up."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.width = max((width(line) for line in self.lines), default=0)
        self.height = len(self.lines)


def layout(cols, rows, summaries=()):
    """The banner's lines for a pane `cols` x `rows` characters big.

    `summaries` are the hardware summary as Blocks, fullest first. A couple
    of rows are kept free for the prompt.
    """
    for summary in summaries:
        if summary.width <= cols and summary.height <= rows - 2:
            return list(summary.lines)
    return []
