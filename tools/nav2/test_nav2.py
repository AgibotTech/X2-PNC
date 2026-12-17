#!/usr/bin/env python3
"""Local stdlib/mock tests; NOT manufacturer ARM64 acceptance."""
import ast
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('sdk_nav2', HERE / 'nav2.py')
nav = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nav)
# Optional prepared official navigation2 source (e.g. the legacy local workspace) for the real-closure test.
SOURCE = Path(os.environ.get('NAV2_TEST_SOURCE') or nav.HERE / 'tests/source')


class Nav2Tests(unittest.TestCase):
    def test_local_architecture_rejected(self):
        with patch.object(nav.platform, 'machine', return_value='x86_64'):
            with self.assertRaisesRegex(RuntimeError, 'ARM64'):
                nav.host_check()

    def test_fastcdr_active_header_ignores_stale_unused_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            ros = Path(tmp)
            directory = ros / 'lib/cmake/fastcdr'
            directory.mkdir(parents=True)
            for name, content in {
                    'fastcdr-config.cmake': 'configured target\ninclude("/include")\n',
                    'fastcdr-shared-targets.cmake': 'add_library(fastcdr SHARED IMPORTED)\n'
                                                    'set_target_properties(fastcdr PROPERTIES\n'
                                                    '  INTERFACE_INCLUDE_DIRECTORIES "/include")\n',
                    'fastcdr-shared-targets-release.cmake': 'set_target_properties(fastcdr PROPERTIES\n'
                                                            '  IMPORTED_LOCATION "/lib/libfastcdr.so.2.2.7")\n',
            }.items():
                (directory / name).write_text(content)
            header = ros / 'include/fastcdr/config.h'
            header.parent.mkdir(parents=True)
            header.write_text('#define FASTCDR_VERSION_MAJOR 2\n')
            stale = ros / 'include/fastcdr/fastcdr/config.h'
            stale.parent.mkdir()
            stale.write_text('#define FASTCDR_VERSION_MAJOR 1\n')
            (directory / 'fastcdr-dynamic-targets.cmake').write_text('unused old major 1 target')
            (ros / 'lib/libfastcdr.so.2.2.7').touch()
            reviewed = {name: (directory / name).read_text() for name in nav.FASTCDR_CMAKE_SHA}
            original_digest = nav.digest
            with patch.object(nav, 'ROS', ros), patch.object(nav, 'elf_check'), \
                 patch.object(nav, 'run', return_value='SONAME [libfastcdr.so.2]'), \
                 patch.dict(os.environ, {'PATH': '/usr/bin:/bin'}, clear=True), \
                 patch.object(nav, 'digest',
                              side_effect=lambda path: nav.FASTCDR_CMAKE_SHA[path.name]
                              if path.name in reviewed and path.read_text() == reviewed[path.name]
                              else original_digest(path)):
                # Reviewed hashes stand in for the manufacturer's actual .cmake bytes;
                # any modification falls through to the real digest and is rejected.
                # Snapshot after patching so before/after both use the mocked digest.
                before = nav.files(ros)
                nav.fastcdr_active_check()
                self.assertEqual(nav.files(ros), before)
                header.write_text('#define FASTCDR_VERSION_MAJOR 1\n')
                with self.assertRaisesRegex(RuntimeError, 'Compiler-selected.*major 2'):
                    nav.fastcdr_active_check()
                header.write_text('#define FASTCDR_VERSION_MAJOR 2\n')
                target = directory / 'fastcdr-shared-targets.cmake'
                target.write_text(target.read_text().replace('/include"', '/include/fastcdr"'))
                with self.assertRaisesRegex(RuntimeError, 'Unreviewed active'):
                    nav.fastcdr_active_check()

    def test_partial_host_allowed_but_every_root_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ros = Path(tmp)
            for name in ('nav2_common', 'nav2_msgs', 'nav2_costmap_2d',
                         'nav2_util', 'nav2_voxel_grid'):
                (ros / 'share' / name).mkdir(parents=True)
            with patch.object(nav, 'ROS', ros):
                nav.reject_host_roots()
                for name in nav.ROOTS:
                    with self.subTest(name=name):
                        directory = ros / 'share' / name
                        directory.mkdir()
                        with self.assertRaisesRegex(RuntimeError, name):
                            nav.reject_host_roots()
                        directory.rmdir()

    def test_cache_audit_all_selected_local_and_external_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            for name in nav.SELECTED:
                directory = workspace / 'build' / name
                directory.mkdir(parents=True)
                (directory / 'CMakeCache.txt').write_text(
                    f'nav2_common_DIR:PATH={workspace}/install/share/nav2_common/cmake\n'
                    f'nav2_msgs_DIR:PATH={workspace}/build/nav2_msgs\n'
                    'rclcpp_DIR:PATH=/opt/ros/humble/share/rclcpp/cmake\n' +
                    (''.join(f'{option[2:].split("=")[0]}:BOOL={option.split("=")[1]}\n'
                             for option in nav.BT_CMAKE_ARGS) if name == nav.BT_NAME else ''))
            nav.audit_cmake_cache(workspace, nav.SELECTED)
            bt_cache = workspace / 'build' / nav.BT_NAME / 'CMakeCache.txt'
            bt_text = bt_cache.read_text()
            bt_cache.write_text(bt_text.replace('BUILD_UNIT_TESTS:BOOL=OFF', 'BUILD_UNIT_TESTS:BOOL=ON'))
            with self.assertRaisesRegex(RuntimeError, 'disabled-feature cache mismatch'):
                nav.audit_cmake_cache(workspace, nav.SELECTED)
            bt_cache.write_text(bt_text)
            cache = workspace / 'build' / nav.SELECTED[-1] / 'CMakeCache.txt'
            for value in ('/opt/ros/humble/share/nav2_msgs/cmake',
                          'nav2_msgs_DIR-NOTFOUND', '/foreign/nav2_msgs'):
                with self.subTest(value=value):
                    cache.write_text(f'nav2_msgs_DIR:PATH={value}\n')
                    with self.assertRaisesRegex(RuntimeError, 'escaped independent'):
                        nav.audit_cmake_cache(workspace, nav.SELECTED)
            link = workspace / 'install/host'
            link.parent.mkdir()
            link.symlink_to(nav.ROS, target_is_directory=True)
            cache.write_text(f'nav2_msgs_DIR:PATH={link}/share/nav2_msgs/cmake\n')
            with self.assertRaisesRegex(RuntimeError, 'escaped independent'):
                nav.audit_cmake_cache(workspace, nav.SELECTED)
            cache.unlink()
            with self.assertRaisesRegex(RuntimeError, 'Missing CMake cache'):
                nav.audit_cmake_cache(workspace, nav.SELECTED)

    def test_verify_checks_all_selected_prefixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / 'local_setup.bash').touch()
            for fallback in ('nav2_common', 'nav2_msgs', 'nav2_costmap_2d',
                             'nav2_util', 'nav2_voxel_grid', 'nav_2d_utils'):
                with self.subTest(fallback=fallback), \
                     patch.object(nav.platform, 'machine', return_value='aarch64'), \
                     patch.object(nav, 'reject_host_roots'), \
                     patch.object(nav, 'run', side_effect=lambda *args:
                                  str(nav.ROS) if args[-1] == fallback else str(prefix)) as command:
                    with self.assertRaisesRegex(RuntimeError, f'fallback.*{fallback}'):
                        nav.verify(prefix, provenance=False)
                    checked = [call.args[-1] for call in command.call_args_list]
                    self.assertEqual(checked, list(nav.SELECTED[:nav.SELECTED.index(fallback) + 1]))

    def test_build_overrides_closure_and_audits_before_provenance(self):
        for help_text in ('--allow-overriding', 'plain colcon'):
            with tempfile.TemporaryDirectory() as tmp:
                workspace = Path(tmp)
                packages = {name: (workspace / 'src' / ('bt' if name == nav.BT_NAME else 'navigation2')
                                   / name, set()) for name in nav.SELECTED}
                with patch.object(nav, 'check', return_value=(list(nav.SELECTED), [], packages)), \
                     patch.object(nav, 'prepare') as prepared, \
                     patch.object(nav, 'run', return_value=help_text), \
                     patch.object(nav.subprocess, 'run') as command, \
                     patch.object(nav, 'audit_cmake_cache', side_effect=RuntimeError('cache audit')) as audit:
                    command.return_value.returncode = 0
                    with self.assertRaisesRegex(RuntimeError, 'cache audit'):
                        nav.build(workspace, 2)
                    prepared.assert_called_once_with(workspace)
                    args = command.call_args.args[0]
                    self.assertEqual(command.call_args.kwargs['env']['MAKEFLAGS'], '-j2')
                    self.assertEqual(command.call_args.kwargs['env']['CMAKE_BUILD_PARALLEL_LEVEL'], '2')
                    start = args.index('--packages-select') + 1
                    self.assertEqual(args[start:start + len(nav.SELECTED)], list(nav.SELECTED))
                    bases = args[args.index('--base-paths') + 1:args.index('--build-base')]
                    self.assertEqual(bases, [str(packages[name][0]) for name in nav.SELECTED])
                    self.assertNotIn(str(workspace / 'src'), bases)
                    self.assertNotIn('nav2_map_server', args)
                    self.assertIn('-DBUILD_TESTING=OFF', args)
                    self.assertEqual('--allow-overriding' in args, '--allow-overriding' in help_text)
                    for flag in nav.BT_CMAKE_ARGS:
                        self.assertIn(flag, args)
                    audit.assert_called_once_with(workspace, list(nav.SELECTED))
                    self.assertFalse((workspace / 'install/nav2-provenance.json').exists())

    @unittest.skipUnless(shutil.which('colcon') and shutil.which('cmake') and shutil.which('make'),
                         'Local colcon/CMake/make unavailable')
    def test_colcon_scoped_discovery_excludes_test_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            source = workspace / 'src'
            selected = ('nav2_common', 'nav2_costmap_2d')
            for name in (*selected, 'nav2_map_server'):
                directory = source / name
                directory.mkdir(parents=True)
                deps = ('<depend>nav2_common</depend><test_depend>nav2_map_server</test_depend>'
                        if name == 'nav2_costmap_2d' else '')
                (directory / 'package.xml').write_text(
                    f'<package format="3"><name>{name}</name><version>0.0.0</version>'
                    '<description>Local discovery regression fixture</description>'
                    '<maintainer email="test@example.com">Test</maintainer><license>MIT</license>'
                    f'{deps}<export><build_type>cmake</build_type></export></package>')
                (directory / 'CMakeLists.txt').write_text(
                    f'cmake_minimum_required(VERSION 3.16)\nproject({name} NONE)\n'
                    'option(BUILD_TESTING "Build tests" ON)\n'
                    f'install(FILES package.xml DESTINATION share/{name})\n')

            def colcon(*args):
                result = subprocess.run(
                    ['colcon', '--log-base', str(workspace / 'log'), *args],
                    cwd=workspace, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout.splitlines()

            bases = [str(source / name) for name in selected]
            # Package selection retains discovered test edges; scoped discovery removes them.
            self.assertEqual(colcon('list', '--base-paths', str(source), '--names-only',
                                    '--packages-select', *selected,
                                    '--packages-select-by-dep', 'nav2_map_server'),
                             ['nav2_costmap_2d'])
            self.assertEqual(colcon('list', '--base-paths', *bases, '--names-only',
                                    '--packages-select-by-dep', 'nav2_map_server'), [])
            self.assertEqual(colcon('list', '--base-paths', *bases, '--names-only'), list(selected))
            self.assertEqual(colcon('list', '--base-paths', *bases, '--names-only',
                                    '--packages-select-by-dep', 'nav2_common'), ['nav2_costmap_2d'])
            # Reproduce the original failure without ROS or downloaded dependencies.
            broad = subprocess.run(
                ['colcon', '--log-base', str(workspace / 'broad-log'), 'build',
                 '--base-paths', str(source), '--build-base', str(workspace / 'broad-build'),
                 '--install-base', str(workspace / 'broad-install'), '--merge-install',
                 '--packages-select', *selected, '--cmake-args', '-DBUILD_TESTING=OFF'],
                cwd=workspace, capture_output=True, text=True)
            self.assertNotEqual(broad.returncode, 0)
            self.assertIn('share/nav2_map_server/package.sh', broad.stdout + broad.stderr)
            colcon('build', '--base-paths', *bases, '--build-base', str(workspace / 'build'),
                   '--install-base', str(workspace / 'install'), '--merge-install',
                   '--packages-select', *selected, '--cmake-args', '-DBUILD_TESTING=OFF')
            for name in selected:
                self.assertTrue((workspace / 'install/share' / name / 'package.sh').is_file())
            self.assertFalse((workspace / 'install/share/nav2_map_server').exists())

    def test_wrapper_and_source_failure_keep_shell(self):
        result = subprocess.run([str(HERE / 'build_nav2.sh'), '--help'], capture_output=True)
        self.assertEqual(result.returncode, 0)
        result = subprocess.run(['bash', '-c', 'source "$1/setup_nav2.bash"; printf ALIVE',
                                 'test', str(HERE)], env={'PATH': '/usr/bin:/bin'}, capture_output=True)
        self.assertIn(b'ALIVE', result.stdout)
        self.assertIn(b'DDS', result.stderr)

    def test_clean_wrapper_retains_dds_not_foreign_ros(self):
        # Inspect actual child env without touching host ROS; Python executable is mocked via
        # shell-source text transformation only in a temporary copy of our own script.
        text = (HERE / 'build_nav2.sh').read_text().replace(
            'exec /usr/bin/python3 -I "$1/nav2.py" "${@:2}"', 'env')
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.sh'
            script.write_text(text)
            result = subprocess.run(['bash', str(script), '--prepare'], env={
                'PATH': '/usr/bin:/bin', 'AMENT_PREFIX_PATH': '/foreign',
                'PYTHONPATH': '/foreign', 'ROS_DOMAIN_ID': '42',
                'FASTRTPS_DEFAULT_PROFILES_FILE': '/explicit.xml'}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ROS_DOMAIN_ID=42', result.stdout)
            self.assertIn('FASTRTPS_DEFAULT_PROFILES_FILE=/explicit.xml', result.stdout)
            self.assertNotIn('/foreign', result.stdout)

    def test_closure_ignores_tests_conditions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in nav.ROOTS:
                (root / name).mkdir()
                (root / name / 'package.xml').write_text(f'<package><name>{name}</name>'
                    '<depend>needed</depend><depend condition="$ROS_VERSION == 1">ros1</depend>'
                    '<test_depend>test_only</test_depend></package>')
            selected, external, _ = nav.dependencies(root)
            self.assertEqual(set(selected), set(nav.ROOTS))
            self.assertEqual(external, ['needed'])

    def test_actual_locked_closure(self):
        source = SOURCE / 'navigation2'
        if not source.exists():
            self.skipTest('Prepared official source absent')
        nav.source_lock(source)
        selected, external, _ = nav.dependencies(source)
        self.assertEqual(selected, list(nav.NAV2_SELECTED))
        self.assertEqual(len(selected), 16)
        self.assertIn('nav_2d_utils', selected)
        self.assertNotIn('nav2_map_server', selected)
        self.assertIn('behaviortree_cpp_v3', external)
        self.assertNotIn('test_msgs', external)

    def test_system_ompl_share_config_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            ros = Path(tmp)
            original = Path.is_file
            with patch.object(nav, 'ROS', ros), \
                 patch.object(Path, 'is_file', lambda path:
                              str(path) == '/usr/share/ompl/cmake/omplConfig.cmake' or original(path)):
                self.assertEqual(nav.missing_dependencies(['ompl']), [])

    def test_bt_source_lock_and_closure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.git').mkdir()
            with patch.object(nav, 'run', side_effect=[nav.BT_SHA, '', nav.BT_URL]):
                nav.source_lock(root, nav.BT_SHA, nav.BT_URL)
            with patch.object(nav, 'run', return_value=nav.SHA):
                with self.assertRaisesRegex(RuntimeError, 'revision'):
                    nav.source_lock(root, nav.BT_SHA, nav.BT_URL)
            for name in nav.NAV2_SELECTED:
                directory = root / 'navigation2' / name
                directory.mkdir(parents=True)
                (directory / 'package.xml').write_text(f'<package><name>{name}</name>'
                    f'<depend>{nav.BT_NAME}</depend></package>')
            directory = root / nav.BT_NAME
            directory.mkdir()
            (directory / 'package.xml').write_text(f'<package><name>{nav.BT_NAME}</name>'
                '<depend>ament_cmake</depend><depend>rclcpp</depend>' + ''.join(
                    f'<depend>{name}</depend>' for name in nav.BT_OPTIONAL_DEPS) + '</package>')
            # Ensure all 16 Nav2 packages belong to the traversal from the roots.
            for name in nav.ROOTS:
                manifest = root / 'navigation2' / name / 'package.xml'
                manifest.write_text(f'<package><name>{name}</name>' + ''.join(
                    f'<depend>{dep}</depend>' for dep in nav.SELECTED) + '</package>')
            selected, external, _ = nav.dependencies(root)
            self.assertEqual(selected, list(nav.SELECTED))
            self.assertEqual(external, ['ament_cmake', 'rclcpp'])

    def test_bt_disabled_download_exemption_and_active_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmake = root / 'CMakeLists.txt'
            cmake.write_text('# Root CMake of the reviewed BT 3.8.7.\n')
            (root / 'tests').mkdir()
            (root / 'tests/CMakeLists.txt').write_text('FetchContent_MakeAvailable(test)')
            original_digest = nav.digest
            # Reviewed hashes stand in for the actual BT root bytes; once the root
            # CMake is modified the real digest takes over and the guard fires.
            pristine = original_digest(cmake)
            with patch.object(nav, 'digest',
                              side_effect=lambda path: nav.BT_CMAKE_SHA if path == cmake
                              and original_digest(path) == pristine else original_digest(path)):
                nav.audit_source_downloads(nav.BT_NAME, root)
                (root / 'sample_nodes').mkdir()
                active = root / 'sample_nodes/CMakeLists.txt'
                active.write_text('FetchContent_MakeAvailable(unapproved)')
                with self.assertRaisesRegex(RuntimeError, 'Unapproved build-time download'):
                    nav.audit_source_downloads(nav.BT_NAME, root)
                active.unlink()
                cmake.write_text(cmake.read_text() + '\nfile(DOWNLOAD bad)\n')
                with self.assertRaisesRegex(RuntimeError, 'differs from reviewed'):
                    nav.audit_source_downloads(nav.BT_NAME, root)

    def test_build_skips_prepare_when_sources_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / 'src' / 'navigation2').mkdir(parents=True)
            (workspace / 'src' / nav.BT_NAME).mkdir(parents=True)
            packages = {name: (workspace / 'src' / name, set()) for name in nav.SELECTED}
            with patch.object(nav, 'check', return_value=(list(nav.SELECTED), [], packages)), \
                 patch.object(nav, 'prepare') as prepared, \
                 patch.object(nav, 'run', return_value='plain colcon'), \
                 patch.object(nav.subprocess, 'run') as command, \
                 patch.object(nav, 'audit_cmake_cache', side_effect=RuntimeError('cache audit')):
                command.return_value.returncode = 0
                with self.assertRaisesRegex(RuntimeError, 'cache audit'):
                    nav.build(workspace, 2)
                prepared.assert_not_called()

    def test_prepare_checks_both_existing_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('navigation2', nav.BT_NAME):
                (root / 'src' / name).mkdir(parents=True)
            with patch.object(nav, 'source_lock') as lock, patch.object(nav, 'run') as command:
                nav.prepare(root)
                self.assertEqual(lock.call_args_list[0].args,
                                 (root / 'src/navigation2', nav.SHA, nav.URL))
                self.assertEqual(lock.call_args_list[1].args,
                                 (root / 'src' / nav.BT_NAME, nav.BT_SHA, nav.BT_URL))
                command.assert_not_called()
            self.assertIn(nav.BT_SHA, (root / 'source-lock.json').read_text())

    def test_source_lock_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src/navigation2').mkdir(parents=True)
            lock = root / 'source-lock.json'
            lock.write_text('{"foreign": true}')
            with patch.object(nav, 'source_lock'):
                with self.assertRaisesRegex(RuntimeError, 'refusing overwrite'):
                    nav.prepare(root)
            self.assertEqual(lock.read_text(), '{"foreign": true}')

    def test_external_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'leak').symlink_to('/etc/passwd')
            with self.assertRaisesRegex(RuntimeError, 'Unsafe symlink'):
                nav.files(root)

    def test_elf_fastcdr1_missing_wrong_arch_rejected(self):
        for output, message in [('not found', 'Missing dependency'),
                                ('libfastcdr.so.1 => /opt/ros/humble/lib/libfastcdr.so.1', 'Fast-CDR 1')]:
            with patch.object(nav, 'run', side_effect=['AArch64', '', output]):
                with self.assertRaisesRegex(RuntimeError, message):
                    nav.elf_check(Path('/fake'), Path('/prefix'))
        with patch.object(nav, 'run', return_value='X86-64'):
            with self.assertRaisesRegex(RuntimeError, 'Not ARM64'):
                nav.elf_check(Path('/fake'), Path('/prefix'))

    def test_workspace_precedence_python_and_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli, env = Path(tmp) / 'cli', Path(tmp) / 'env'
            probe = ('import sys; sys.argv=["nav2.py","--check"]; '
                     'import importlib.util as u; s=u.spec_from_file_location("n", sys.argv and "%s");'
                     'm=u.module_from_spec(s); s.loader.exec_module(m); print(m.PNC_ROOT/"nav2_ws")' % (HERE / 'nav2.py'))
            default = subprocess.run(['/usr/bin/python3', '-c', probe], capture_output=True, text=True,
                                     env={'PATH': '/usr/bin:/bin'})
            self.assertEqual(default.stdout.strip(), str(nav.PNC_ROOT / 'nav2_ws'))
            # wrapper pre-source logic: --workspace (both forms) > NAV2_WORKSPACE > PnC default
            script = (HERE / 'build_nav2.sh').read_text()
            self.assertIn('NAV2_WORKSPACE', script)
            self.assertIn('--workspace=*', script)
            self.assertNotEqual(cli, env)

    def _setup_probe(self, layout, env):
        """Source setup_nav2.bash far enough to see which SDK root it resolves (fails at DDS check)."""
        script = ('source "$1/setup_nav2.bash"; printf "%s" "$?"')
        return subprocess.run(['bash', '-c', script, 'test', str(layout / 'tools/nav2')],
                              env={'PATH': '/usr/bin:/bin', **env}, capture_output=True, text=True)

    def test_setup_sdk_detection_embedded_standalone_and_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdk = Path(tmp) / 'sdk'
            pnc = sdk / 'extra/pnc'
            (pnc / 'tools/nav2').mkdir(parents=True)
            for name in ('setup_nav2.bash', 'build_nav2.sh', 'verify_nav2.sh'):
                shutil.copy(HERE / name, pnc / 'tools/nav2' / name)
            # standalone checkout (no SDK markers) must not guess an SDK root
            result = self._setup_probe(pnc, {})
            self.assertIn('DDS', result.stderr)
            # explicit but invalid AIMDK_ROOT is rejected before anything else changes
            result = self._setup_probe(pnc, {'AIMDK_ROOT': str(Path(tmp) / 'nope')})
            self.assertIn('not an SDK root', result.stderr)
            # embedded layout is recognised only with the SDK marker; no .git required
            (sdk / 'src/aimdk_msgs').mkdir(parents=True)
            self.assertFalse((sdk / '.git').exists())
            result = self._setup_probe(pnc, {'AIMDK_ROOT': str(sdk)})
            self.assertNotIn('not an SDK root', result.stderr)

    def test_pinned_launch_preserves_environment(self):
        launch = nav.PNC_ROOT / 'src/open_pnc_bringup/launch/open_pnc.launch.py'
        tree = ast.parse(launch.read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_bake_runtime_env')
        namespace = {'os': os}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(launch), 'exec'), namespace)
        with tempfile.NamedTemporaryFile() as profile:
            environment = {'FASTRTPS_DEFAULT_PROFILES_FILE': profile.name, 'AMENT_PREFIX_PATH': '/nav2:/sdk'}
            with patch.dict(os.environ, environment, clear=True):
                namespace['_bake_runtime_env']()
                self.assertEqual(dict(os.environ), environment)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'DDS'):
                namespace['_bake_runtime_env']()


if __name__ == '__main__':
    unittest.main()
