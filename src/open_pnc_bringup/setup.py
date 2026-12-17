from pathlib import Path
from setuptools import find_packages, setup

package_name = 'open_pnc_bringup'


def share_files():
    entries = [('share/ament_index/resource_index/packages', ['resource/' + package_name]),
               ('share/' + package_name, ['package.xml', 'README.md'])]
    for directory in ('config', 'launch', 'behavior_trees', 'tools', 'nav2_overrides'):
        groups = {}
        for path in Path(directory).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                groups.setdefault(str(Path('share')/package_name/path.parent), []).append(str(path))
        entries.extend(sorted(groups.items()))
    return entries


setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test', 'test.*']),
    data_files=share_files(),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='AIMDK maintainers',
    maintainer_email='noreply@example.com',
    description='Nav2 bringup with independent SLAM and obstacle inputs and predictive rotation braking',
    license='TODO: License declaration',
    entry_points={'console_scripts': [
        'static_map_bridge = open_pnc_bringup.static_map_bridge:main',
        'ffs_map_bridge = open_pnc_bringup.ffs_map_bridge:main',
        'cmd_vel_bridge = open_pnc_bringup.cmd_vel_bridge:main',
        'navigation_ready = open_pnc_bringup.navigation_ready:main',
    ]},
)
