#!/usr/bin/env python3
"""PnC-owned, fail-closed Nav2 preparation and in-container build (stdlib only)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
PNC_ROOT = HERE.parent.parent
ROS = Path('/opt/ros/humble')
SHA = '1c68c212db01f9f75fcb8263a0fbb5dfa711bdea'
URL = 'https://github.com/ros-navigation/navigation2.git'
BT_NAME = 'behaviortree_cpp_v3'
BT_SHA = '669392a6fafd7ac2f47fad88f581c6913c47ae89'
BT_URL = 'https://github.com/BehaviorTree/BehaviorTree.CPP.git'
BT_LOCK = {'repository': BT_URL, 'tag': '3.8.7', 'commit': BT_SHA}
# Reviewed root contains a test-only FetchContent block, disabled below.
BT_CMAKE_SHA = '2f19ec0f961d52a48b3f1b856e171f089a5e9a81055daaf51a6cd80db786c432'
BT_OPTIONAL_DEPS = {'libboost-coroutine-dev', 'libboost-coroutine', 'libzmq3-dev', 'libncurses-dev'}
BT_CMAKE_ARGS = ('-DBUILD_EXAMPLES=OFF', '-DBUILD_UNIT_TESTS=OFF', '-DBUILD_TOOLS=OFF',
                 '-DBUILD_MANUAL_SELECTOR=OFF', '-DENABLE_COROUTINES=OFF',
                 '-DCMAKE_DISABLE_FIND_PACKAGE_ZMQ=ON')
# Reviewed manufacturer Fast-CDR shared-target layout: include=/include, library=libfastcdr.so.2.2.7,
# default shared selection when static is absent. Unknown layouts fail closed in fastcdr_active_check.
FASTCDR_CMAKE_SHA = {
    'fastcdr-config.cmake': '00b8cd37428d69736967f041c74799352df74c64207cc244c8b40a5ae91ff532',
    'fastcdr-shared-targets.cmake': '1afd624b98d4bb6d9cd724da683b145e9df329696108d6e9c685d22a4e26eaaa',
    'fastcdr-shared-targets-release.cmake': 'c8370c605515952ad650efe0ee14c261cc0ee76606939b5b37c7bf6338f1c234',
}
ROOTS = ('nav2_controller', 'nav2_planner', 'nav2_bt_navigator', 'nav2_behaviors',
         'nav2_lifecycle_manager', 'nav2_smac_planner',
         'nav2_regulated_pure_pursuit_controller')
# Full dependency closure of the pinned seven roots, including host-overlapping libraries.
NAV2_SELECTED = tuple(sorted((*ROOTS, 'nav2_behavior_tree', 'nav2_common', 'nav2_core',
                              'nav2_costmap_2d', 'nav2_msgs', 'nav2_util', 'nav2_voxel_grid',
                              'nav_2d_msgs', 'nav_2d_utils')))
SELECTED = tuple(sorted((*NAV2_SELECTED, BT_NAME)))
NODES = dict(zip(ROOTS[:5], ('controller_server', 'planner_server', 'bt_navigator',
                            'behavior_server', 'lifecycle_manager')))
TAGS = {'depend', 'build_depend', 'build_export_depend', 'buildtool_depend',
        'buildtool_export_depend', 'exec_depend'}
# These manifest rosdep keys are system dependencies, not ROS package names.
SYSTEM = {'eigen': 'libeigen3-dev', 'nlohmann-json-dev': 'nlohmann-json3-dev',
          'libboost-program-options-dev': 'libboost-program-options-dev',
          'libboost-program-options': 'libboost-program-options1.74.0',
          'python3-yaml': 'python3-yaml'}


def fail(message):
    raise RuntimeError(message)


def run(*args, cwd=None):
    result = subprocess.run([str(a) for a in args], cwd=cwd, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        fail(f"Command failed: {' '.join(map(str, args))}\n{result.stderr}")
    return result.stdout.strip()


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def contained(path, root):
    return path.resolve().is_relative_to(root.resolve())


def files(root):
    """No external symlinks, devices, or directory symlinks; internal file links OK."""
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            if not contained(path, root) or not path.is_file():
                fail(f'Unsafe symlink: {path}')
        elif path.is_dir():
            continue
        elif not path.is_file():
            fail(f'Unsupported file: {path}')
        result[path.relative_to(root).as_posix()] = digest(path)
    return result


def source_lock(source, sha=SHA, url=URL):
    if f'version: {sha}' not in (HERE / 'nav2.repos').read_text():
        fail('nav2.repos and implementation lock differ.')
    if not (source / '.git').exists():
        fail(f'Source missing: {source}; run --prepare for the two approved official repositories.')
    if run('git', '-C', source, 'rev-parse', 'HEAD') != sha:
        fail('Source revision does not match nav2.repos lock; no automatic replacement.')
    if run('git', '-C', source, 'status', '--porcelain', '--untracked-files=all'):
        fail('Source is dirty; refusing an unrecorded build.')
    if run('git', '-C', source, 'remote', 'get-url', 'origin') != url:
        fail('Source origin differs from authorized official repository.')


def prepare(workspace):
    lock = {'repository': URL, 'tag': '1.1.18', 'commit': SHA, 'validated': False,
            'behaviortree': BT_LOCK}
    lock_path = workspace / 'source-lock.json'
    if lock_path.exists() and json.loads(lock_path.read_text()) != lock:
        fail('Existing source-lock differs; refusing overwrite.')
    workspace.mkdir(parents=True, exist_ok=True)
    for name, sha, url, tag in (('navigation2', SHA, URL, '1.1.18'),
                               (BT_NAME, BT_SHA, BT_URL, '3.8.7')):
        source = workspace / 'src' / name
        if source.exists():
            source_lock(source, sha, url)
        else:
            # Download into a new empty staging directory, never overwrite an existing tree.
            with tempfile.TemporaryDirectory(prefix='.nav2-source-', dir=workspace) as stage:
                checkout = Path(stage) / name
                run('git', '-c', 'core.hooksPath=/dev/null', 'clone', '--no-checkout',
                    '--depth', '1', '--branch', tag, url, checkout)
                run('git', '-c', 'core.hooksPath=/dev/null', '-C', checkout,
                    'checkout', '--detach', sha)
                source_lock(checkout, sha, url)
                source.parent.mkdir(exist_ok=True)
                checkout.rename(source)
        print(f'Prepared {source}; locked {sha}')
    if not lock_path.exists():
        write_json(lock_path, lock)
    print('validated=false (not target acceptance).')


def dependencies(source):
    packages = {}
    for path in source.rglob('package.xml'):
        tree = ET.parse(path).getroot()
        name = tree.findtext('name')
        deps = set()
        for element in tree:
            if element.tag not in TAGS:
                continue
            condition = element.get('condition')
            if condition:
                # Never eval manifest text. Only the pinned Humble conditions are allowed.
                match = re.fullmatch(r'\$ROS_VERSION\s*==\s*([12])', condition)
                if not match:
                    fail(f'Unreviewed manifest condition in {path}: {condition}')
                if match[1] != '2':
                    continue
            deps.add(element.text.strip())
        if name == BT_NAME:
            # These manifest deps belong only to explicitly disabled optional BT features.
            deps.difference_update(BT_OPTIONAL_DEPS)
        if name in packages:
            fail(f'Duplicate source package: {name}')
        packages[name] = (path.parent, deps)
    selected, external = set(), set()
    pending = list(ROOTS)
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        if name not in packages:
            external.add(name)
            continue
        selected.add(name)
        pending.extend(packages[name][1])
    return sorted(selected), sorted(external), packages


def missing_dependencies(external):
    missing = []
    for name in external:
        if name in SYSTEM:
            result = subprocess.run(['dpkg-query', '-W', '-f=${Status}', SYSTEM[name]],
                                    text=True, capture_output=True)
            present = result.returncode == 0 and result.stdout == 'install ok installed'
        else:
            present = (ROS / 'share/ament_index/resource_index/packages' / name).is_file()
            if name == 'ompl':
                present = present or (Path('/usr/share/ompl/cmake/omplConfig.cmake').is_file()) or bool(
                    list(Path('/usr').glob('lib/*/cmake/ompl/omplConfig.cmake')))
        if not present:
            missing.append(name)
    return missing


def elf_check(path, prefix, require_fastcdr=False):
    header = run('readelf', '-h', path)
    if 'AArch64' not in header:
        fail(f'Not ARM64 ELF: {path}')
    dynamic = run('readelf', '-d', path)
    linked = run('ldd', path)
    if 'not found' in linked or re.search(r'libfastcdr\.so\.1(?:\D|$)', dynamic + linked):
        fail(f'Missing dependency or forbidden Fast-CDR 1: {path}\n{linked}')
    if require_fastcdr and not re.search(r'NEEDED.*\[libfastcdr\.so\.2\]', dynamic):
        fail(f'Typesupport must directly use manufacturer libfastcdr.so.2: {path}')
    for resolved in re.findall(r'=>\s+(/\S+)', linked):
        lib = Path(resolved)
        if not any(contained(lib, root) for root in (prefix, ROS, Path('/usr/lib'), Path('/lib'),
                                                     Path('/usr/local/lib'), Path('/usr/local/cuda/lib64'),
                                                     Path('/host-libs'))):
            fail(f'Unexpected runtime library prefix: {path}: {lib}')
        if lib.name.startswith(('libfastcdr', 'libfastrtps', 'librmw_', 'librcl')) and not contained(lib, ROS):
            fail(f'Middleware escaped manufacturer ROS: {lib}')
    return linked


def reject_host_roots():
    # Manufacturer images may contain partial Nav2 libraries, never the main roots.
    present = [name for name in ROOTS if (ROS / 'share' / name).exists()]
    if present:
        fail('Host Nav2 main roots forbidden; use manufacturer target without the seven roots. Found: '
             + ', '.join(present))


def audit_cmake_cache(workspace, selected):
    """Selected-package find_package results must not fall back to host libraries."""
    for name in selected:
        cache = workspace / 'build' / name / 'CMakeCache.txt'
        if not cache.is_file():
            fail(f'Missing CMake cache: {cache}')
        lines = cache.read_text().splitlines()
        if name == BT_NAME:
            for option in BT_CMAKE_ARGS:
                key, value = option[2:].split('=', 1)
                if not any(f'{key}:{kind}={value}' in lines for kind in ('BOOL', 'UNINITIALIZED')):
                    fail(f'BehaviorTree disabled-feature cache mismatch: {cache}: {option}')
        for line in lines:
            match = re.fullmatch(r'([^:=]+)_DIR:[^=]+=(.*)', line)
            if not match or match[1] not in selected:
                continue
            value = Path(match[2])
            if not value.is_absolute() or not any(contained(value, workspace / base)
                                                for base in ('install', 'build')):
                fail(f'Selected dependency escaped independent Nav2 build: {cache}: {line}')


def fastcdr_active_check():
    """Read-only check of the reviewed manufacturer shared target and selected header.

    Unknown CMake layouts fail closed: these exact files establish include=/include,
    library=libfastcdr.so.2.2.7 and default shared selection when static is absent.
    Unreferenced legacy dynamic targets and nested headers are deliberately ignored.
    """
    directory = ROS / 'lib/cmake/fastcdr'
    for name, expected in FASTCDR_CMAKE_SHA.items():
        path = directory / name
        if not path.is_file() or not contained(path, ROS) or digest(path) != expected:
            fail(f'Unreviewed active manufacturer Fast-CDR CMake layout: {path}')
    if (directory / 'fastcdr-static-targets.cmake').exists() or sorted(
            p.name for p in directory.glob('fastcdr-shared-targets-*.cmake')) != [
                'fastcdr-shared-targets-release.cmake']:
        fail('Ambiguous/unreviewed active Fast-CDR target selection.')
    if os.environ.get('fastcdr_DIR') and Path(os.environ['fastcdr_DIR']).resolve() != directory.resolve():
        fail('Inherited fastcdr_DIR overrides manufacturer target.')
    header = ROS / 'include/fastcdr/config.h'
    library = ROS / 'lib/libfastcdr.so.2.2.7'
    if not header.is_file() or not contained(header, ROS) or not library.is_file() or not contained(library, ROS):
        fail('Active manufacturer Fast-CDR header/library missing or escaped.')
    result = subprocess.run(['c++', '-E', '-dM', '-H', '-x', 'c++', '-I', str(ROS / 'include'), '-'],
                            input='#include <fastcdr/config.h>\n', text=True, capture_output=True)
    selected = re.findall(r'^\.+ (.+/fastcdr/config\.h)\s*$', result.stderr, re.MULTILINE)
    if result.returncode or selected != [str(header)] or not re.search(
            r'^#define\s+FASTCDR_VERSION_MAJOR\s+2\s*$', result.stdout, re.MULTILINE):
        fail('Compiler-selected manufacturer Fast-CDR header is missing/inconsistent with major 2.')
    elf_check(library, ROS)
    if not re.search(r'SONAME.*\[libfastcdr\.so\.2\]', run('readelf', '-d', library)):
        fail('Active Fast-CDR SONAME does not match major 2.')


def host_check(overlay=None):
    if platform.machine() not in ('aarch64', 'arm64'):
        fail('ARM64 manufacturer container required; local x86/Fast-CDR 1 is NOT acceptance.')
    for tool in ('colcon', 'cmake', 'git', 'readelf', 'ldd', 'c++', 'make', 'findmnt'):
        if not shutil.which(tool):
            fail(f'Missing build tool: {tool}; request provisioned manufacturer image, no automatic apt.')
    mount = run('findmnt', '-T', ROS, '-n', '-o', 'TARGET,OPTIONS').split()
    if len(mount) != 2 or mount[0] not in ('/opt/ros', str(ROS)) or 'ro' not in mount[1].split(','):
        fail('/opt/ros must be the manufacturer host read-only container mount; preserve run.sh.')
    if os.environ.get('ROS_DISTRO') != 'humble':
        fail('Manufacturer /opt/ros/humble/local_setup.bash did not establish Humble.')
    for key in ('AMENT_PREFIX_PATH', 'CMAKE_PREFIX_PATH', 'COLCON_PREFIX_PATH'):
        for value in os.environ.get(key, '').split(':'):
            if value and not contained(Path(value), ROS) and not (overlay and contained(Path(value), overlay)):
                fail(f'Inherited non-manufacturer underlay in {key}: {value}')
    reject_host_roots()
    fastcdr_active_check()


def host_fingerprint():
    # Conservative firmware ABI binding: package manifests + middleware headers/config/binaries.
    paths = set((ROS / 'share').glob('*/package.xml'))
    for directory in ('include/fastcdr', 'include/fastrtps', 'share/fastcdr', 'share/fastrtps',
                      'lib/cmake/fastcdr', 'lib/cmake/fastrtps'):
        paths.update(p for p in (ROS / directory).rglob('*') if p.is_file())
    paths.update(p for p in (ROS / 'lib').glob('*.so*') if p.is_file())
    record = {str(p.relative_to(ROS)): digest(p) for p in sorted(paths)}
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def audit_source_downloads(name, directory):
    disabled = {'tests', 'examples', 'tools'} if name == BT_NAME else set()
    for path in directory.rglob('*'):
        if not path.is_file() or (path.suffix != '.cmake' and path.name != 'CMakeLists.txt'):
            continue
        if disabled.intersection(path.relative_to(directory).parts[:-1]):
            continue
        if name == BT_NAME and path == directory / 'CMakeLists.txt':
            if digest(path) != BT_CMAKE_SHA:
                fail('BehaviorTree root CMake differs from reviewed disabled-test download block.')
            continue
        if re.search(r'FetchContent|ExternalProject_Add|file\s*\(\s*DOWNLOAD', path.read_text()):
            fail(f'Unapproved build-time download: {path}')


def check(workspace):
    host_check()
    source_lock(workspace / 'src/navigation2')
    source_lock(workspace / 'src' / BT_NAME, BT_SHA, BT_URL)
    selected, external, packages = dependencies(workspace / 'src')
    if tuple(selected) != SELECTED:
        fail('Pinned source closure differs from the reviewed 17 packages (16 Nav2 + BehaviorTree).')
    print('Source closure: ' + ', '.join(selected))
    print('Required external dependencies (manufacturer/system only): ' + ', '.join(external))
    missing = missing_dependencies(external)
    if missing:
        fail('Missing dependencies: ' + ', '.join(missing) +
             '\nThis tool never runs apt/rosdep install or fetches additional repositories. Request ABI-compatible'
             ' manufacturer provisioning or separate explicit dependency approval, then rerun --check.')
    parent = workspace if workspace.exists() else workspace.parent
    if not os.access(parent, os.W_OK):
        fail(f'Workspace parent not writable: {parent}')
    # Only active reviewed CMake paths may build; disabled BT test downloads are exempt.
    for name in selected:
        audit_source_downloads(name, packages[name][0])
    return selected, external, packages


def verify(prefix, provenance=True):
    if platform.machine() not in ('aarch64', 'arm64'):
        fail('ARM64 artifact runtime required; static x86 is not acceptance.')
    reject_host_roots()
    if not (prefix / 'local_setup.bash').is_file():
        fail(f'Missing Nav2 build: {prefix}; run --build first.')
    inventory = files(prefix)
    if provenance:
        metadata = json.loads((prefix / 'nav2-provenance.json').read_text())
        if metadata['prefix'] != str(prefix) or metadata['commit'] != SHA or metadata.get('behaviortree') != BT_LOCK or metadata.get('bt_cmake_args') != list(BT_CMAKE_ARGS) or metadata['architecture'] != 'aarch64':
            fail('Fixed-prefix/source/architecture provenance mismatch; artifact is not relocatable.')
        if metadata['host_fingerprint'] != host_fingerprint():
            fail('Manufacturer ROS fingerprint differs; rebuild/reaccept for this firmware.')
        inventory.pop('nav2-provenance.json', None)
        if inventory != metadata['files']:
            fail('Artifact file checksums differ from provenance.')
        packages = metadata['packages']
        if packages != list(SELECTED):
            fail('Artifact package closure differs from the reviewed 17 packages.')
    else:
        packages = SELECTED
    for name in packages:
        actual = run('ros2', 'pkg', 'prefix', name)
        if Path(actual).resolve() != prefix.resolve():
            fail(f'Package fallback/overlay override forbidden: {name}: {actual}')
    for name, executable in NODES.items():
        path = prefix / 'lib' / name / executable
        if not path.is_file() or not os.access(path, os.X_OK):
            fail(f'Missing executable: {path}')
    types = ('nav2_smac_planner::SmacPlanner2D',
             'nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController')
    found = set()
    for path in (prefix / 'share').rglob('*.xml'):
        try:
            found.update(c.get('type') for c in ET.parse(path).iter('class'))
        except ET.ParseError:
            continue
    if not set(types).issubset(found):
        fail('Required SmacPlanner2D/RPP plugin declarations missing.')
    for library in ('libnav2_smac_planner_2d.so', 'libnav2_regulated_pure_pursuit_controller.so'):
        if not (prefix / 'lib' / library).is_file():
            fail(f'Required plugin library missing: {prefix}/lib/{library}')
    for path in prefix.rglob('*'):
        if path.is_file():
            with path.open('rb') as stream:
                is_elf = stream.read(4) == b'\x7fELF'
            if is_elf:
                elf_check(path, prefix, 'nav2_msgs__rosidl_typesupport_fastrtps' in path.name)
    support = list((prefix / 'lib').glob('libnav2_msgs__rosidl_typesupport_fastrtps_*.so'))
    if not support:
        fail('Nav2 FastRTPS message typesupport missing.')
    for key in ('FASTRTPS_DEFAULT_PROFILES_FILE', 'FASTDDS_DEFAULT_PROFILES_FILE'):
        value = os.environ.get(key)
        if value and not os.access(value, os.R_OK):
            fail(f'DDS profile unreadable: {key}={value}')
    if not any(os.environ.get(k) for k in ('FASTRTPS_DEFAULT_PROFILES_FILE', 'FASTDDS_DEFAULT_PROFILES_FILE')):
        fail('Explicit manufacturer DDS profile required; setup never guesses/overwrites it.')
    print(f'Verified static prefixes/ELF/checksums: {prefix}; DDS samples/planning NOT tested here.')


def build(workspace, jobs):
    # One-command entry: fetch the locked sources only if missing, then check and build.
    if not (workspace / 'src' / 'navigation2').exists() or not (workspace / 'src' / BT_NAME).exists():
        prepare(workspace)
    selected, external, packages = check(workspace)
    for name in ('build', 'log', 'install'):
        if (workspace / name).exists():
            fail(f'Refusing existing {workspace / name}; remove manually after inspection.')
    prefix = workspace / 'install'
    override_args = ['--allow-overriding', *selected] if '--allow-overriding' in run('colcon', 'build', '--help') else []
    # Selection alone leaves discovered test dependencies in colcon's build graph,
    # requiring their package.sh even with BUILD_TESTING=OFF. Limit discovery too.
    command = ['colcon', '--log-base', str(workspace / 'log'), 'build', '--base-paths',
               *(str(packages[name][0]) for name in selected),
               '--build-base', str(workspace / 'build'),
               '--install-base', str(prefix), '--merge-install', '--packages-select', *selected,
               *override_args,
               '--parallel-workers', str(jobs), '--cmake-args', '-DBUILD_TESTING=OFF',
               '-DCMAKE_BUILD_TYPE=Release', '-DFETCHCONTENT_FULLY_DISCONNECTED=ON',
               *BT_CMAKE_ARGS]
    # JOBS controls per-package -j; env can override, default keeps the old 2.
    environment = dict(os.environ)
    environment.setdefault('MAKEFLAGS', f'-j{jobs}')
    environment.setdefault('CMAKE_BUILD_PARALLEL_LEVEL', str(jobs))
    if subprocess.run(command, cwd=workspace, env=environment).returncode:
        fail(f'Nav2 build failed; inspect {workspace}/log; no artifact is validated.')
    audit_cmake_cache(workspace, selected)
    metadata = {'commit': SHA, 'tag': '1.1.18', 'repository': URL, 'validated': False,
                'behaviortree': BT_LOCK, 'bt_cmake_args': list(BT_CMAKE_ARGS),
                'architecture': 'aarch64', 'prefix': str(prefix), 'packages': selected,
                'external_dependencies': external, 'host_fingerprint': host_fingerprint(),
                'compiler': run('c++', '--version'), 'cmake': run('cmake', '--version'),
                'files': files(prefix)}
    write_json(prefix / 'nav2-provenance.json', metadata)
    run('bash', '--noprofile', '--norc', '-c',
        'source "$1/local_setup.bash" && /usr/bin/python3 -I "$2" --verify --workspace "$3"',
        'nav2', prefix, HERE / 'nav2.py', workspace)
    print('Build complete, validated=false. Target DDS/planning/persistence acceptance still required.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ('check', 'prepare', 'build', 'verify'):
        mode.add_argument('--' + option, action='store_true')
    parser.add_argument('--workspace', type=Path,
                        default=Path(os.environ.get('NAV2_WORKSPACE') or PNC_ROOT / 'nav2_ws'))
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    workspace = args.workspace.absolute()
    if workspace != workspace.resolve() or any(c in str(workspace) for c in '\n\r: '):
        fail('Use a canonical absolute workspace without symlinks, spaces, colon or newlines.')
    if args.jobs < 1:
        fail('--jobs must be positive.')
    if args.prepare:
        prepare(workspace)
    elif args.check:
        check(workspace)
    elif args.build:
        build(workspace, args.jobs)
    elif args.verify:
        verify(workspace / 'install')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, ET.ParseError) as error:
        print(f'nav2: {error}', file=__import__('sys').stderr)
        raise SystemExit(1)
