#!/usr/bin/env python3
"""Turn an SVG into a rotating 3D ASCII logo.

    tools/make_logo.py logo.svg

The SVG's shape is extruded into a solid, lit from the upper left, and
rendered as it turns once around its vertical axis, in plain ASCII shading
like the classic spinning donut. Each size goes to tiling_terminal/logo/
<width>.txt, its frames separated by form feeds; the terminal plays them
in turn and shows the largest size that fits.

Needs Pillow (python3-pil) and GdkPixbuf's SVG loader, both standard on GNOME.
"""

import argparse
import math
import os

import gi

gi.require_version('GdkPixbuf', '2.0')

from gi.repository import GdkPixbuf  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, '..', 'tiling_terminal', 'logo')

WIDTHS = [12, 16, 20, 26]
FRAMES = 96  # one full turn
DEPTH = 0.22  # how thick the solid is, as a share of the logo's width
# A character cell's width over its height. It depends on the font and its
# size; 0.44 suits common monospace fonts at their usual sizes.
ASPECT = 0.44
RAMP = '.,-~:;=!*#$@'  # darkest to brightest
LIGHT = (-0.45, -0.55, -1.0)  # towards the light: left, up, towards you
AMBIENT = 0.08
SHINE = 0.45  # strength of the specular highlight
BEVEL = 1.2  # rounded rim around the faces, in character cells
PERSPECTIVE = 5.0  # camera distance, in logo widths: smaller is more dramatic
SAMPLES = 4  # surface samples per character cell, across and down


def render(svg, width, height):
    """The SVG as ink coverage (0 paper .. 255 ink), width x height."""
    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(svg, width, height, False)
    mode = 'RGBA' if pixbuf.get_has_alpha() else 'RGB'
    image = Image.frombytes(mode, (pixbuf.get_width(), pixbuf.get_height()),
                            pixbuf.get_pixels(), 'raw', mode, pixbuf.get_rowstride())
    paper = Image.new('RGBA', image.size, 'white')
    ink = Image.alpha_composite(paper, image.convert('RGBA')).convert('L')
    return ink.point(lambda p: 255 - p)


def shape(svg, cols, aspect):
    """The SVG's ink, cropped and SAMPLES pixels wide per column.

    Returns (ink, width, height, rows): the ink image, its size in (square)
    pixels, and how many text rows it takes so it keeps its proportions in
    cells `aspect` as wide as they are tall.
    """
    probe = render(svg, 1000, 1000)
    left, top, right, bottom = probe.point(lambda p: 255 if p > 40 else 0).getbbox()
    width = cols * SAMPLES
    height = round(width * (bottom - top) / (right - left))
    full = render(svg, round(1000 * width / (right - left)), round(1000 * height / (bottom - top)))
    x0 = round(left * full.width / 1000)
    y0 = round(top * full.height / 1000)
    ink = full.crop((x0, y0, x0 + width, y0 + height))
    rows = max(1, round(cols * (bottom - top) / (right - left) * aspect))
    return ink, width, height, rows


def surface(ink, depth):
    """Points on the solid with their outward normals, as (x, y, z, nx, ny, nz).

    x and y are ink pixels centred on the middle of the shape; the solid runs
    from z = -depth / 2 (the front, facing you) to depth / 2.
    """
    width, height = ink.size
    solid = ink.point(lambda p: 255 if p >= 128 else 0)
    inside = solid.load()
    # A blurred copy gives smooth normals around the outline, and the
    # bevelled rim of the faces.
    soft = solid.filter(ImageFilter.GaussianBlur(1.5)).load()
    blur = BEVEL * SAMPLES
    rim = solid.filter(ImageFilter.GaussianBlur(blur)).load()
    tilt = 2 * blur / 255  # turns the rim's slope into a normal that leans ~45° at most
    cx, cy = width / 2, height / 2
    half = depth / 2
    points = []
    for y in range(height):
        for x in range(width):
            if not inside[x, y]:
                continue
            px, py = x - cx + 0.5, y - cy + 0.5
            bx = -(_at(rim, x + 1, y, width, height) - _at(rim, x - 1, y, width, height)) * tilt
            by = -(_at(rim, x, y + 1, width, height) - _at(rim, x, y - 1, width, height)) * tilt
            for z, nz in ((-half, -1.0), (half, 1.0)):  # front, back
                length = math.sqrt(bx * bx + by * by + 1)
                points.append((px, py, z, bx / length, by / length, nz / length))
            edge = any(not (0 <= x + dx < width and 0 <= y + dy < height and inside[x + dx, y + dy])
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if edge:
                gx = _at(soft, x + 1, y, width, height) - _at(soft, x - 1, y, width, height)
                gy = _at(soft, x, y + 1, width, height) - _at(soft, x, y - 1, width, height)
                length = math.hypot(gx, gy) or 1.0
                nx, ny = -gx / length, -gy / length  # out of the ink
                steps = max(2, round(depth))
                for i in range(steps + 1):
                    z = -half + depth * i / steps
                    points.append((px, py, z, nx, ny, 0.0))
    return points


def _at(pixels, x, y, width, height):
    if 0 <= x < width and 0 <= y < height:
        return pixels[x, y]
    return 0


def frame(points, angle, cols, rows, width, height):
    """The solid turned `angle` radians about its vertical axis, as text."""
    lx, ly, lz = LIGHT
    norm = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / norm, ly / norm, lz / norm
    # Halfway between the light and your eye, for the highlight.
    hx, hy, hz = lx, ly, lz - 1
    norm = math.sqrt(hx * hx + hy * hy + hz * hz)
    hx, hy, hz = hx / norm, hy / norm, hz / norm
    camera = PERSPECTIVE * width
    # Leave room for the side nearest you, which perspective makes bigger.
    grow = camera / (camera - width / 2)
    span_x, span_y = width * grow, height * grow
    c, s = math.cos(angle), math.sin(angle)
    nearest = [[None] * cols for _ in range(rows)]
    for x, y, z, nx, ny, nz in points:
        rx = x * c + z * s
        rz = -x * s + z * c
        scale = camera / (camera + rz)
        col = int((rx * scale + span_x / 2) / span_x * cols)
        row = int((y * scale + span_y / 2) / span_y * rows)
        if not (0 <= col < cols and 0 <= row < rows):
            continue
        rnx = nx * c + nz * s
        rnz = -nx * s + nz * c
        if rnz > 0.05:
            continue  # faces away from you
        best = nearest[row][col]
        if best is None or rz < best[0]:
            light = max(0.0, rnx * lx + ny * ly + rnz * lz)
            shine = max(0.0, rnx * hx + ny * hy + rnz * hz) ** 24
            nearest[row][col] = (rz, min(1.0, AMBIENT + (1 - AMBIENT - SHINE / 2) * light
                                         + SHINE * shine))
    lines = []
    for row in nearest:
        chars = []
        for cell in row:
            if cell is None:
                chars.append(' ')
            else:
                chars.append(RAMP[min(len(RAMP) - 1, int(cell[1] * len(RAMP)))])
        lines.append(''.join(chars))
    return lines


def logo(svg, cols, frames, depth, aspect):
    ink, width, height, rows = shape(svg, cols, aspect)
    points = surface(ink, depth * width)
    return [frame(points, 2 * math.pi * i / frames, cols, rows, width, height)
            for i in range(frames)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('svg')
    parser.add_argument('--out', default=DEFAULT_OUT, help='folder to write the logos to')
    parser.add_argument('--widths', type=int, nargs='+', default=WIDTHS,
                        help=f'sizes in columns (default: {" ".join(map(str, WIDTHS))})')
    parser.add_argument('--frames', type=int, default=FRAMES,
                        help=f'frames in one full turn ({FRAMES})')
    parser.add_argument('--depth', type=float, default=DEPTH,
                        help=f'thickness, as a share of the width ({DEPTH})')
    parser.add_argument('--aspect', type=float, default=ASPECT,
                        help=f"a character cell's width over its height ({ASPECT})")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    for old in os.listdir(args.out):
        if old.endswith('.txt'):
            os.unlink(os.path.join(args.out, old))
    for cols in args.widths:
        frames = logo(args.svg, cols, args.frames, args.depth, args.aspect)
        path = os.path.join(args.out, f'{cols}.txt')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\f\n'.join('\n'.join(lines) + '\n' for lines in frames))
        print(f'{path}: {cols} x {len(frames[0])}, {len(frames)} frames')


if __name__ == '__main__':
    main()
