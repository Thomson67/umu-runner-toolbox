"""Verify which runner supplies a Windows module after a real return sync."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

if __package__:
    from . import test_runner_switch as fixtures
else:
    import test_runner_switch as fixtures


class SwitchProvenanceTests(unittest.TestCase):
    def setUp(self):
        # Reuse the guard and shell wrapper harness without rediscovering its tests.
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.a, self.b = fx.first, fx.second
        self.windows = fx.source / fixtures.WINDOWS
        self.private = fx.runtime / fixtures.WINDOWS
        fx.old.unlink()
        # Skip the harness's simulated first-run edits unless explicitly requested.
        (fx.source / 'user.reg').write_text('previous session')

    def run_session(self, runner):
        self.fx.log.write_text('')
        try:
            self.fx.guard(runner, compressed=False)
        except subprocess.CalledProcessError:
            self.fail(self.fx.log.read_text())
        self.fx.session(runner)
        self.assertIn('wine_persistence_result=success', self.fx.log.read_text())

    def assert_private(self, relative, module):
        private = self.private / relative
        self.assertFalse(private.is_symlink())
        self.assertEqual(private.read_bytes(), module.read_bytes())
        self.assertFalse(private.samefile(module))

    def test_retired_media_is_omitted_only_in_the_selected_copy(self):
        links = {}
        for directory in fixtures.ARCH:
            relative = Path(directory) / 'winegstreamer.dll'
            links[relative] = self.fx.link(relative).resolve(strict=True)
            self.fx.module(self.b, directory + '/winedmo.dll')
        for runner in (self.a, self.b, self.a):
            self.run_session(runner)
            for relative, original in links.items():
                source = self.windows / relative
                self.assertTrue(source.is_symlink())
                self.assertEqual(source.resolve(strict=True), original)
                if runner == self.b:
                    self.assertFalse(os.path.lexists(self.private / relative))
                else:
                    self.assert_private(relative, original)

    def test_removed_runner_then_two_successors_preserve_the_module_identity(self):
        relative = Path('system32/shared.dll')
        lib = Path('files/lib/wine/x86_64-windows/shared.dll')
        third = self.fx.runners / 'dwproton-11.0-20-UMU'
        shutil.copytree(self.b, third, symlinks=True)
        (third / lib).write_bytes(fixtures.pe(0x8664, 'third runner'))
        shutil.rmtree(self.a)
        source = self.windows / relative
        self.assertTrue(source.is_symlink())
        self.assertFalse(source.exists())

        # The real wrapper harness also replaces the 32-bit copy with local data.
        (self.fx.source / 'user.reg').unlink()
        (self.windows / 'obsolete.txt').touch()
        for runner in (self.b, third, self.b):
            self.run_session(runner)
            self.assert_private(relative, runner / lib)
            self.assertTrue(source.is_symlink())
            self.assertEqual(source.resolve(strict=True), self.b / lib)
            native = self.windows / 'syswow64/shared.dll'
            self.assertFalse(native.is_symlink())
            self.assertEqual(native.read_bytes(), b'customized')
            self.assertEqual((self.private / 'syswow64/shared.dll').read_bytes(), b'customized')
            self.assertFalse(self.a.exists())

    def test_wrong_system_path_architecture_rejected_before_detaching_any_file(self):
        # B supplies both variants. Picking the ABI solely from A's link would
        # silently put a valid PE in the wrong Windows or .NET directory.
        modules = {}
        for directory in fixtures.ARCH:
            rel = directory + '/component.dll'
            modules[directory] = self.fx.module(self.a, rel)
            self.fx.module(self.b, rel)
        paths = {
            'system32': 'syswow64',
            'syswow64': 'system32',
            'Microsoft.NET/Framework/v4.0.30319': 'system32',
            'Microsoft.NET/Framework64/v2.0.50727': 'syswow64',
        }
        for directory, wrong in paths.items():
            for option in ('--defer-modules', '--materialized'):
                with self.subTest(directory=directory, option=option):
                    prefix = (self.fx.runtime if option == '--materialized'
                              else self.fx.root / 'guarded.wine')
                    if prefix.exists():
                        shutil.rmtree(prefix)
                    shutil.copytree(self.fx.source, prefix, symlinks=True)
                    windows = prefix / fixtures.WINDOWS
                    bad = windows / directory / 'component.dll'
                    bad.parent.mkdir(parents=True, exist_ok=True)
                    bad.symlink_to(modules[wrong])
                    result = self.fx.invoke(prefix, option)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('component.dll', result.stderr)
                    self.assertEqual(bad.readlink(), modules[wrong])
                    for folder in fixtures.ARCH:
                        self.assertTrue((windows / folder / 'shared.dll').is_symlink())

    def test_exact_template_allows_other_wine_paths_and_extensions(self):
        paths = ('system32/wbem/provider.dll', 'system32/spool/drivers/x64/3/driver.dll',
                 'syswow64/spool/drivers/w32x86/3/driver.dll', 'system32/screen.scr')
        modules = {rel: self.fx.link(rel).resolve(strict=True) for rel in paths}
        templates = self.a / 'files/share/default_pfx' / fixtures.WINDOWS
        for rel in paths:
            (templates / rel).unlink()
        shutil.copytree(self.fx.source, self.fx.runtime, symlinks=True)
        unknown = self.fx.invoke(self.fx.runtime, '--materialized')
        self.assertNotEqual(unknown.returncode, 0)
        for rel, module in modules.items():
            self.assertIn(rel, unknown.stderr)
            self.assertTrue((self.private / rel).is_symlink())
            template = templates / rel
            template.symlink_to(os.path.relpath(module, template.parent))

        self.run_session(self.b)
        for rel, module in modules.items():
            self.assertFalse(os.path.lexists(self.private / rel))
            self.assertEqual((self.windows / rel).resolve(strict=True), module)
        self.run_session(self.a)
        for rel, module in modules.items():
            self.assert_private(rel, module)
            self.assertTrue((self.windows / rel).is_symlink())

    def test_declared_alias_uses_each_runners_own_pe(self):
        relative = Path('system32/provider.dll')
        modules = {}
        for runner, name in ((self.a, 'legacy-provider.dll'), (self.b, 'modern-provider.dll')):
            module = self.fx.module(runner, 'system32/' + name)
            template = runner / 'files/share/default_pfx' / fixtures.WINDOWS / relative
            template.with_name(name).rename(template)
            modules[runner] = module
        source = self.windows / relative
        source.symlink_to(modules[self.a])
        for runner in (self.b, self.a, self.b):
            self.run_session(runner)
            self.assert_private(relative, modules[runner])
            self.assertTrue(source.is_symlink())
            self.assertEqual(source.resolve(strict=True), modules[self.a])

    def test_native_module_under_a_template_path_is_not_replaced(self):
        relative = Path('system32/provider.dll')
        for runner in (self.a, self.b):
            self.fx.module(runner, relative)
        source = self.windows / relative
        custom = fixtures.pe(0x8664, 'custom provider')
        source.write_bytes(custom)
        for runner in (self.b, self.a):
            self.run_session(runner)
            self.assertFalse(source.is_symlink())
            self.assertEqual(source.read_bytes(), custom)
            self.assertEqual((self.private / relative).read_bytes(), custom)

    def test_graphics_modules_are_private_and_follow_the_selected_runner(self):
        for lib, folder, machine in (('lib64', 'system32', 0x8664), ('lib', 'syswow64', 0x14c)):
            for component, name in (('dxvk', 'dxgi.dll'), ('vkd3d-proton', 'd3d12.dll')):
                for runner in (self.a, self.b):
                    module = runner / 'files' / lib / 'wine' / component / name
                    module.parent.mkdir(parents=True, exist_ok=True)
                    module.write_bytes(fixtures.pe(machine, runner.name + name))
                    if runner == self.a:
                        (self.windows / folder / name).symlink_to(module)
        for runner in (self.b, self.a):
            self.run_session(runner)
            for lib, folder in (('lib64', 'system32'), ('lib', 'syswow64')):
                for component, name in (('dxvk', 'dxgi.dll'), ('vkd3d-proton', 'd3d12.dll')):
                    module = Path('files') / lib / 'wine' / component / name
                    self.assert_private(Path(folder) / name, runner / module)
                    self.assertEqual((self.windows / folder / name).readlink(), self.a / module)

    def test_graphics_wrong_bitness_is_not_a_valid_omission(self):
        for runner, machine in ((self.a, 0x8664), (self.b, 0x14c)):
            dll = runner / 'files/lib64/wine/dxvk/dxgi.dll'
            dll.parent.mkdir(parents=True)
            dll.write_bytes(fixtures.pe(machine, runner.name))
            if runner == self.a:
                (self.windows / 'system32/dxgi.dll').symlink_to(dll)
        shutil.copytree(self.fx.source, self.fx.runtime, symlinks=True)
        result = self.fx.invoke(self.fx.runtime, '--materialized')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('dxgi.dll', result.stderr)
        self.assertTrue((self.private / 'system32/shared.dll').is_symlink())

    def test_incompatible_selected_template_alias_refuses_a_mixed_prefix(self):
        relative = Path('system32/provider.dll')
        original = self.fx.link(relative)
        other = self.fx.module(self.b, 'syswow64/other.dll')
        template = self.b / 'files/share/default_pfx' / fixtures.WINDOWS / relative
        template.symlink_to(other)
        shutil.copytree(self.fx.source, self.fx.runtime, symlinks=True)
        rejected = self.fx.invoke(self.fx.runtime, '--materialized')
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('provider.dll', rejected.stderr)
        self.assertEqual((self.private / relative).readlink(), original.readlink())

    def test_explicit_win32_prefix_uses_32_bit_system32(self):
        (self.fx.source / 'system.reg').write_text('WINE REGISTRY Version 2\n#arch=win32\n')
        directory = self.windows / 'system32'
        shared = directory / 'shared.dll'
        shared.unlink()
        shared.symlink_to((self.windows / 'syswow64/shared.dll').readlink())
        shutil.rmtree(self.windows / 'syswow64')
        self.run_session(self.b)
        self.assert_private('system32/shared.dll', self.b / 'files/lib/wine/i386-windows/shared.dll')
        wrong = directory / 'bad.dll'
        wrong.symlink_to(self.fx.module(self.a, 'system32/bad.dll'))
        result = self.fx.invoke(self.fx.source, '--defer-modules')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('bad.dll', result.stderr)
        self.assertTrue(shared.is_symlink())
