#!/usr/bin/env python3
"""Build the source overrides against a matching Nav2 Humble underlay."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

# Also works from the installed share directory after sourcing open_pnc_bringup.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_pnc_bringup.mode_config import OVERRIDE_REVISIONS

PACKAGES = tuple(OVERRIDE_REVISIONS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True, help='Separate build/install output directory')
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]/'nav2_overrides'
    if os.environ.get('ROS_DISTRO') != 'humble':
        parser.error('Source ROS 2 Humble and the Nav2 underlay first')
    for name in ('nav2_core', 'nav2_costmap_2d', 'nav2_util'):
        prefix = Path(subprocess.check_output(['ros2', 'pkg', 'prefix', name], text=True).strip())
        version = ET.parse(prefix/'share'/name/'package.xml').getroot().findtext('version')
        if version != '1.1.18':
            parser.error(f'{name} is {version}; these deployed source overrides require Nav2 1.1.18')
    output = args.workspace.expanduser().resolve()
    if output == source or output.is_relative_to(source):
        parser.error('The output workspace must be outside nav2_overrides')
    output.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ)
    environment.setdefault('CMAKE_BUILD_PARALLEL_LEVEL', '2')
    environment.setdefault('OPENBLAS_NUM_THREADS', '1')
    command = ['colcon', '--log-base', str(output/'log'), 'build', '--base-paths',
               *[str(source/name) for name in PACKAGES], '--packages-select', *PACKAGES,
               '--build-base', str(output/'build'), '--install-base', str(output/'install'),
               '--executor', 'sequential', '--cmake-args', '-DBUILD_TESTING=OFF', '-DCMAKE_BUILD_TYPE=Release']
    subprocess.run(command, check=True, env=environment)
    for name in PACKAGES:
        marker = output/'install'/name/'share'/name/'open_pnc_revision.json'
        if json.loads(marker.read_text()).get('revision') != OVERRIDE_REVISIONS[name]:
            raise RuntimeError('Missing compiled revision marker: ' + name)
    print('Built navigation fixes. Source this before building/launching open_pnc_bringup:')
    print('source ' + str(output/'install/local_setup.bash'))


if __name__ == '__main__':
    main()
