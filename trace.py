import argparse
import csv
import math
import os
import subprocess
import tempfile
import tomllib
from pathlib import Path

RADIANCE = Path(__file__).resolve().parent / 'radiance'
TRACE_FLAGS = (
    '-I+',                  # Measure irradiance at each point and surface normal.
    '-h-',                  # Suppress the output header to leave only RGB values.

    '-ab', '6',             # Allow up to six diffuse bounces for indirect light.
    '-ad', '16384',         # Set the base number of indirect-light samples.
    '-as', '8192',          # Add samples where indirect lighting varies most.
    '-aa', '0',             # Disable interpolation between indirect-light samples.

    '-lr', '10',            # Limit the overall number of ray reflections to ten.
    '-lw', '0.000001',      # Stop rays below this estimated contribution.

    '-dc', '1',             # Use full certainty for the direct-light threshold test.
    '-dt', '0',             # Test all direct light sources for occlusion.
    '-ds', '0.04',          # Subdivide sources until sample size / distance is below 0.04.
    '-dj', '0.7',           # Jitter direct-light sample positions within each subdivision.
)


def compile_ies(project, photometry, lights, binaries, workspace, runtime):
    source = (project / photometry['ies']).resolve()
    if not source.is_file():
        raise FileNotFoundError(f'IES file not found: {source}')

    multiplier = photometry.get('multiplier', 1.0)
    origin_z = photometry['origin_z']
    if not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError('IES multiplier must be finite and positive')
    if not math.isfinite(origin_z):
        raise ValueError('IES mounting origin must be finite')

    fixtures = workspace / 'fixtures.rad'
    with fixtures.open('wb') as target:
        for index, (x, y) in enumerate(lights, 1):
            name = f'fixture{index}'
            subprocess.run(
                [
                    binaries / 'ies2rad', '-dm', '-t', 'default',
                    '-m', str(multiplier), '-o', name, source,
                ],
                cwd=workspace,
                env=runtime,
                check=True,
            )
            subprocess.run(
                [binaries / 'xform', '-t', str(x), str(y), str(origin_z), f'{name}.rad'],
                cwd=workspace,
                env=runtime,
                stdout=target,
                check=True,
            )
    return fixtures


def calculate(project, output, radiance=RADIANCE):
    with (project / 'map.toml').open('rb') as source:
        config = tomllib.load(source)

    step = config['step']
    points = [
        ((column + 0.5) * step, (row + 0.5) * step)
        for row in range(round(config['length'] / step))
        for column in range(round(config['width'] / step))
    ]

    # Sample the work surface on a grid. +Z is the sensor normal, not the light direction.
    rays = ''.join(f'{x:.3f} {y:.3f} 0.8 0 0 1\n' for x, y in points)

    scene = (project / 'results' / 'room.rad').resolve()
    binaries = radiance.resolve() / 'bin'

    with tempfile.TemporaryDirectory() as temporary:
        workspace = Path(temporary)
        libraries = (workspace, scene.parent, radiance.resolve() / 'lib')
        runtime = dict(os.environ, RAYPATH=os.pathsep.join(map(str, libraries)))

        scenes = [scene]
        if 'photometry' in config:
            scenes.append(compile_ies(
                project, config['photometry'], config['lights'], binaries, workspace, runtime,
            ))

        octree = workspace / 'room.oct'
        with octree.open('wb') as target:
            # -f embeds the compiled scene instead of referring back to room.rad.
            subprocess.run(
                [binaries / 'oconv', '-f', *scenes],
                stdout=target,
                env=runtime,
                check=True,
            )

        arguments = [
            binaries / 'rtrace',
            *TRACE_FLAGS,
            '-n', str(min(os.cpu_count() or 1, 12)),  # Local worker processes, capped at 12.
            octree,
        ]
        raw = subprocess.check_output(arguments, input=rays, text=True, env=runtime)

    values = [
        179 * sum(
            channel * weight
            for channel, weight in zip(
                map(float, line.split()),
                (0.265, 0.670, 0.065),
                strict=True,
            )
        )
        for line in raw.splitlines()
    ]

    if len(values) != len(points) or not all(
        math.isfinite(value) and value > 0 for value in values
    ):
        raise ValueError('Radiance returned missing or invalid illuminance')

    if config['average_rotated_samples']:
        values = [(first + second) / 2 for first, second in zip(values, reversed(values))]

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('w', newline='', encoding='ascii') as target:
        table = csv.writer(target)
        table.writerow(('x_m', 'y_m', 'illuminance_lux'))
        table.writerows(
            (f'{x:.2f}', f'{y:.2f}', f'{value:.2f}')
            for (x, y), value in zip(points, values)
        )


def main():
    parser = argparse.ArgumentParser(description='Trace a project scene and write illuminance CSV.')
    parser.add_argument('project', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--radiance', type=Path, default=RADIANCE)
    args = parser.parse_args()
    calculate(args.project, args.output, args.radiance)


if __name__ == '__main__':
    main()
