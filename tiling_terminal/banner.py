"""The banner a new window opens with: the logo, and the hardware summary beside it.

It is laid out for the pane's size, so nothing ever wraps: the logo comes in
several sizes, the summary in a full and a compact form, and the largest
arrangement that fits is used. Narrower panes put the summary under the logo,
or drop the logo altogether.

A logo may have several frames (a turn of the rotating logo); every frame of
a logo is padded to the same size, so one can be drawn over another.

No GTK here, so the layout can be tested on its own.
"""

import glob
import os
import re

LOGO_DIR = os.path.join(os.path.dirname(__file__), 'logo')
GAP = 3  # columns between the logo and the summary
ESCAPE = re.compile(r'\x1b\[[0-9;]*m')
RESET = '\x1b[0m'


def width(line):
    """Columns a line takes on screen, colour codes left out."""
    return len(ESCAPE.sub('', line))


class Block:
    """Some lines of text and the space they take up.

    `frames`, if given, are more versions of `lines` to animate through;
    they are all padded to the largest one's size.
    """

    def __init__(self, lines, frames=None):
        frames = [list(f) for f in frames] if frames else [list(lines)]
        self.width = max((width(line) for f in frames for line in f), default=0)
        self.height = max(len(f) for f in frames)
        if len(frames) > 1:
            frames = [[line + ' ' * (self.width - width(line)) for line in f]
                      + [' ' * self.width] * (self.height - len(f)) for f in frames]
        self.frames = frames
        self.lines = frames[0]


def load_logos(folder=LOGO_DIR):
    """Every logo in `folder` (each .txt file is one size), largest first.

    Frames within a file are separated by form feeds.
    """
    logos = []
    for path in glob.glob(os.path.join(folder, '*.txt')):
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
        except OSError:
            continue
        frames = [chunk.strip('\n').split('\n') for chunk in text.split('\f')]
        frames = [f for f in frames if any(line.strip() for line in f)]
        if frames:
            logos.append(Block(frames[0], frames))
    return sorted(logos, key=lambda logo: (logo.width, logo.height), reverse=True)


class Banner:
    """Laid-out banner lines, and where the logo went: rows from the top."""

    def __init__(self, lines, logo=None, logo_top=0):
        self.lines = lines
        self.logo = logo
        self.logo_top = logo_top


def beside(left, right, gap=GAP):
    """`right` to the right of `left`, both centred vertically."""
    height = max(left.height, right.height)

    def centred(block):
        top = (height - block.height) // 2
        return [''] * top + block.lines + [''] * (height - top - block.height)

    out = []
    for a, b in zip(centred(left), centred(right)):
        if b:
            out.append(a + RESET + ' ' * (left.width - width(a) + gap) + b)
        else:
            out.append(a)
    return out


def layout(cols, rows, logos, summaries=()):
    """The Banner for a pane `cols` x `rows` characters big.

    `logos` are Blocks, largest first; `summaries` the hardware summary as
    Blocks, fullest first. A couple of rows are kept free for the prompt.
    """
    room = rows - 2
    logos = [logo for logo in logos if logo.height <= room]

    # The biggest logo that fits wins; the summary goes compact to make room.
    for logo in logos:
        for summary in summaries:
            if logo.width + GAP + summary.width <= cols and summary.height <= room:
                top = (max(logo.height, summary.height) - logo.height) // 2
                return Banner(beside(logo, summary), logo, top)

    smallest = summaries[-1] if summaries else None
    if smallest and smallest.width <= cols and smallest.height <= room:
        for logo in logos:
            if logo.width <= cols and logo.height + 1 + smallest.height <= room:
                return Banner(logo.lines + [''] + smallest.lines, logo, 0)
        return Banner(list(smallest.lines))

    for logo in logos:
        if logo.width <= cols:
            return Banner(list(logo.lines), logo, 0)
    return Banner([])
