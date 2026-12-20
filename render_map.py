# /// script
# requires-python = ">=3.11"
# dependencies = ["resvg-py==0.5.0"]
# ///

import argparse
import csv
import math
import statistics
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from resvg_py import svg_to_bytes

FONTS = Path(__file__).resolve().parent / 'vendor' / 'fonts'
PALETTE = [(26, 29, 61), (35, 95, 139), (30, 147, 133), (164, 192, 85), (255, 223, 127)]
INK = '#172f33'
DIMENSION_INK = '#526264'


@dataclass(frozen=True)
class MapFrame:
    width: float
    length: float
    scale: int = 120
    left: int = 84
    top: int = 110

    @property
    def right(self):
        return round(self.left + self.width * self.scale)

    @property
    def bottom(self):
        return round(self.top + self.length * self.scale)

    def project(self, x, y):
        return self.left + x * self.scale, self.top + y * self.scale


def element(parent, tag, text=None, **attributes):
    node = ET.SubElement(
        parent,
        tag,
        {name.replace('_', '-'): str(value) for name, value in attributes.items()},
    )
    node.text = text
    return node


def hex_color(rgb):
    return '#%02x%02x%02x' % tuple(rgb)


def heat_color(value, maximum):
    scaled = (len(PALETTE) - 1) * min(value / maximum, 1)
    index = min(int(scaled), len(PALETTE) - 2)
    fraction = scaled - index
    return hex_color(
        round(start + (end - start) * fraction)
        for start, end in zip(PALETTE[index], PALETTE[index + 1])
    )


def add_definitions(svg):
    definitions = element(svg, 'defs')
    gradient = element(
        definitions, 'linearGradient', id='lux-scale', x2='0%', y2='100%'
    )
    for index, rgb in enumerate(reversed(PALETTE)):
        element(
            gradient,
            'stop',
            offset=index / (len(PALETTE) - 1),
            stop_color=hex_color(rgb),
        )


def add_heatmap(drawing, frame, points, values, step, maximum):
    heatmap = element(drawing, 'g', id='heatmap', shape_rendering='crispEdges')
    cell_size = step * frame.scale

    for (x, y), value in zip(points, values, strict=True):
        left, top = frame.project(x - step / 2, y - step / 2)
        cell = element(
            heatmap,
            'rect',
            x=f'{left:.2f}',
            y=f'{top:.2f}',
            width=cell_size,
            height=cell_size,
            fill=heat_color(value, maximum),
        )
        element(cell, 'title', f'{value:.1f} лк')


def add_fixtures(drawing, frame, lights):
    fixtures = element(drawing, 'g', id='fixtures')
    for number, (x, y) in enumerate(lights, 1):
        center_x, center_y = frame.project(x, y)
        element(
            fixtures,
            'circle',
            cx=center_x,
            cy=center_y,
            r=12,
            fill='#1a1d3d',
            stroke='white',
            stroke_width=2,
        )
        element(
            fixtures,
            'text',
            str(number),
            x=center_x,
            y=center_y + 4,
            text_anchor='middle',
            fill='white',
            font_size=12,
        )


def add_legend(drawing, frame, maximum):
    legend = element(drawing, 'g', id='legend')
    left = frame.right + 36
    element(legend, 'text', 'лк', x=left, y=frame.top, font_size=14, font_weight='bold')
    element(
        legend,
        'rect',
        x=left,
        y=frame.top + 14,
        width=20,
        height=300,
        fill='url(#lux-scale)',
    )
    for index in range(5):
        label = f'{maximum * (1 - index / 4):g}'
        element(
            legend,
            'text',
            label,
            x=left + 28,
            y=frame.top + 19 + index * 75,
            font_size=13,
        )


def metres(value):
    return f'{value:.2f}'.replace('.', ',') + ' м'


def add_door(drawing, frame, start, width):
    left, bottom = frame.project(start, frame.length)
    right, _ = frame.project(start + width, frame.length)
    door = element(
        drawing,
        'g',
        id='door',
        aria_label=f'Дверь: от {metres(start)} до {metres(start + width)} от левой стены',
    )
    outline = f'M{left:g} {bottom - 12:g}V{bottom:g}H{right:g}V{bottom - 12:g}'
    for stroke, weight in ((INK, 7), ('#fffaf0', 3)):
        element(
            door, 'path', d=outline, fill='none', stroke=stroke, stroke_width=weight
        )
    element(
        door,
        'text',
        'Дверь',
        x=(left + right) / 2,
        y=bottom + 23,
        text_anchor='middle',
        font_size=13,
    )


def add_summary(drawing, frame, values):
    summary = element(drawing, 'g', id='summary')
    stats = (
        ('Средняя', statistics.fmean(values)),
        ('Минимум', min(values)),
        ('Максимум', max(values)),
    )
    column_width = (frame.right - frame.left) / len(stats)
    for index, (label, value) in enumerate(stats):
        center = frame.left + (index + 0.5) * column_width
        element(
            summary,
            'text',
            label,
            x=center,
            y=frame.bottom + 69,
            font_size=15,
            text_anchor='middle',
            fill=DIMENSION_INK,
        )
        element(
            summary,
            'text',
            f'{math.floor(value + 0.5)} лк',
            x=center,
            y=frame.bottom + 96,
            font_size=22,
            font_weight=700,
            text_anchor='middle',
        )


def write_map(path, points, values, lights, *, title, width, length, step, door):
    frame = MapFrame(width, length)
    maximum = max(25, math.ceil(max(values) / 25) * 25)
    canvas_width, canvas_height = frame.right + 126, frame.bottom + 138
    svg = ET.Element(
        'svg',
        {
            'xmlns': 'http://www.w3.org/2000/svg',
            'viewBox': f'0 0 {canvas_width} {canvas_height}',
            'width': str(canvas_width),
            'height': str(canvas_height),
        },
    )
    add_definitions(svg)
    element(svg, 'rect', width=canvas_width, height=canvas_height, fill='#ffffff')
    drawing = element(svg, 'g', fill=INK, font_family='PT Sans, sans-serif')
    element(drawing, 'text', title, x=frame.left, y=72, font_size=34, font_weight=700)

    add_heatmap(drawing, frame, points, values, step, maximum)
    add_fixtures(drawing, frame, lights)
    add_legend(drawing, frame, maximum)
    add_door(drawing, frame, *door)
    add_summary(drawing, frame, values)

    png = svg_to_bytes(
        svg_string=ET.tostring(svg, encoding='unicode'),
        skip_system_fonts=True,
        font_files=[
            str(FONTS / name) for name in ('PTSans-Regular.ttf', 'PTSans-Bold.ttf')
        ],
        zoom=2,
    )
    path.write_bytes(png)


def render_csv(config_path, csv_path, output_dir):
    with config_path.open('rb') as source:
        config = tomllib.load(source)
    with csv_path.open(newline='', encoding='utf-8') as source:
        rows = list(csv.DictReader(source))

    points = [(float(row['x_m']), float(row['y_m'])) for row in rows]
    values = [float(row['illuminance_lux']) for row in rows]
    if not values or any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError('Expected finite, nonnegative illuminance in the CSV')

    map_keys = ('title', 'width', 'length', 'step', 'door', 'lights')
    map_options = {key: config[key] for key in map_keys}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_map(output_dir / 'illuminance.png', points, values, **map_options)


def main():
    parser = argparse.ArgumentParser(
        description='Render illuminance data as a PNG map.'
    )
    parser.add_argument('config', type=Path, help='Map geometry and title in TOML')
    parser.add_argument('csv', type=Path, help='Samples: x_m,y_m,illuminance_lux')
    parser.add_argument('output', type=Path, help='Directory for illuminance.png')
    args = parser.parse_args()
    render_csv(args.config, args.csv, args.output)


if __name__ == '__main__':
    main()
