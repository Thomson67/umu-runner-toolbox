"""Resolve the same graphics and ICU providers across Proton PE layouts."""
import os
from pathlib import Path
import runpy
import shutil
import unittest

if __package__:
    from . import test_runner_switch as fixtures
else:
    import test_runner_switch as fixtures


class GraphicsLayouts(unittest.TestCase):
    def setUp(self):
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.old.unlink()
        (fx.source / 'user.reg').write_text('previous session')
        self.windows = fx.source / fixtures.WINDOWS
        self.files = {}
        for folder, (arch, machine) in fixtures.ARCH.items():
            groups = [('dxvk', 'dxgi.dll'), ('vkd3d-proton', 'd3d12.dll'),
                      ('nvapi', 'nvapi64.dll' if folder == 'system32' else 'nvapi.dll'),
                      ('icu', 'icudt68.dll'), ('icu', 'icuin68.dll'), ('icu', 'icuuc68.dll')]
            legacy_lib = 'lib64' if folder == 'system32' else 'lib'
            for group, name in groups:
                rel = Path(folder) / name
                modern = fx.first / 'files/lib/wine' / group / arch / name
                legacy = fx.second / 'dist' / legacy_lib / 'wine' / group / name
                if group == 'icu':
                    legacy = fx.second / 'files' / legacy_lib / group / name
                self.files[rel] = {fx.first: modern, fx.second: legacy}
                for runner, module in self.files[rel].items():
                    module.parent.mkdir(parents=True, exist_ok=True)
                    module.write_bytes(fixtures.pe(machine, runner.name + group + arch))
                    # Proton can also ship a Wine builtin with exactly the same name.
                    fx.module(runner, rel)
                (self.windows / rel).symlink_to(modern)

    def test_round_trip_prefers_proton_provider_over_builtin_for_both_abis(self):
        fx = self.fx
        for origin, target in ((fx.first, fx.second), (fx.second, fx.first)):
            for rel, files in self.files.items():
                link = self.windows / rel
                link.unlink()
                link.symlink_to(files[origin])
            fx.guard(target, compressed=False)
            for runner in (target, origin):
                fx.session(runner)
                for rel, files in self.files.items():
                    private = fx.runtime / fixtures.WINDOWS / rel
                    self.assertFalse(private.is_symlink())
                    self.assertEqual(private.read_bytes(), files[runner].read_bytes())
                    self.assertFalse(private.samefile(files[runner]))
                    self.assertEqual((self.windows / rel).readlink(), files[origin])

    def test_removed_modern_runner_relinks_legacy_modules(self):
        fx = self.fx
        shutil.rmtree(fx.first)
        fx.guard(fx.second, compressed=False)
        fx.session(fx.second)
        for rel, files in self.files.items():
            self.assertEqual((self.windows / rel).readlink(), files[fx.second])

    def test_icu_only_matches_known_modules_and_layouts(self):
        layout = runpy.run_path(str(fixtures.HELPER))['module_layout']
        for path in ('files/lib/icu/foreign.dll', 'files/lib/wine/icu/wrong/icuuc68.dll',
                     'files/lib/wine/icu/i386-windows/foreign.dll', 'files/lib/other/icuuc68.dll'):
            parts = (Path('old-UMU') / path).parts
            self.assertIsNone(layout(parts, parts[-1]))

    def test_missing_icu_is_omitted_but_an_invalid_replacement_is_refused(self):
        fx = self.fx
        rel = Path('system32/icuuc68.dll')
        (fx.second / 'files/share/default_pfx' / fixtures.WINDOWS / rel).unlink()
        (fx.second / 'files/lib/wine/x86_64-windows' / rel.name).unlink()
        old = self.files[rel][fx.first]
        self.files[rel][fx.second].unlink()
        fx.session(fx.second)
        self.assertFalse(os.path.lexists(fx.runtime / fixtures.WINDOWS / rel))
        self.assertEqual((self.windows / rel).readlink(), old)
        self.files[rel][fx.second].write_bytes(fixtures.pe(0x14c, 'wrong'))
        shutil.rmtree(fx.runtime)
        shutil.copytree(fx.source, fx.runtime, symlinks=True)
        result = fx.invoke(fx.runtime, '--materialized')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(rel), result.stderr)

    def test_bad_modern_replacements_cannot_fall_back_to_the_builtin(self):
        fx = self.fx
        rel = Path('system32/dxgi.dll')
        legacy = self.files[rel][fx.second]
        legacy.unlink()
        replacement = fx.second / 'files/lib/wine/dxvk/x86_64-windows/dxgi.dll'
        replacement.parent.mkdir(parents=True)
        shutil.copytree(fx.source, fx.runtime, symlinks=True)
        for bad in ('wrong-abi', 'malformed', 'foreign', 'missing-target'):
            with self.subTest(bad=bad):
                if bad == 'wrong-abi':
                    replacement.write_bytes(fixtures.pe(0x14c, 'wrong'))
                elif bad == 'malformed':
                    replacement.write_bytes(b'bad')
                else:
                    replacement.symlink_to(self.files[rel][fx.first] if bad == 'foreign' else legacy)
                result = fx.invoke(fx.runtime, '--materialized')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(str(rel), result.stderr)
                self.assertTrue((fx.runtime / fixtures.WINDOWS / 'system32/shared.dll').is_symlink())
                replacement.unlink()

    def test_modern_relative_links_rebase_only_under_the_matching_abi(self):
        fx = self.fx
        relative = runpy.run_path(str(fixtures.HELPER.with_name('prefix-copy.py')))['relative_module']
        for rel, files in self.files.items():
            path = self.windows / rel
            raw = os.path.relpath(files[fx.first], path.parent)
            self.assertEqual(relative(path, raw, fx.runners), files[fx.first])
        link = self.windows / 'syswow64/dxgi.dll'
        link.unlink()
        link.symlink_to(self.files[Path('system32/dxgi.dll')][fx.first])
        result = fx.invoke(fx.source, '--defer-modules')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(link), result.stderr)

    def test_template_alias_to_a_modern_graphics_module(self):
        fx = self.fx
        rel = Path('system32/dxgi.dll')
        entry = fx.second / 'files/share/default_pfx' / fixtures.WINDOWS / rel
        module = fx.second / 'files/lib/wine/dxvk/x86_64-windows/custom.dll'
        module.parent.mkdir(parents=True)
        module.write_bytes(fixtures.pe(0x8664, 'declared provider'))
        entry.unlink()
        entry.symlink_to(module)
        fx.session(fx.second)
        self.assertEqual((fx.runtime / fixtures.WINDOWS / rel).read_bytes(), module.read_bytes())
