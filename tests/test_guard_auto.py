"""Exercise runner selection in the real guard before the wrapper starts."""
import os
import shutil
import subprocess
import unittest

if __package__:
    from . import test_runner_switch as fixtures
else:
    import test_runner_switch as fixtures


class GuardSelectionTests(unittest.TestCase):
    def setUp(self):
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.old.unlink()
        self.trace = fx.root / 'queries'
        self.bottles = fx.root / 'wine-bottles'
        self.relative = fixtures.WINDOWS / 'system32/shared.dll'
        self.original = (fx.source / self.relative).resolve(strict=True)

    def guard(self, rom, selection='', core=''):
        # Skip real mounts, exactly as if the protection phase had succeeded.
        start = fixtures.GUARD.index('    # Detach old runner DLL links')
        block = fixtures.GUARD[start:fixtures.GUARD.index('    ;;', start)]
        block = block.replace('/userdata/system/wine-bottles/windows', str(self.bottles))
        setup = '''set -eu
ROOT="$1"; HELPER="$2"; LOG="$3"
log() { echo "$*" >>"$LOG"; }
batocera-settings-get() {
    echo "$*" >>"$TRACE"
    if [[ "$1" == *.wine-runner ]]; then echo "$PRIMARY"; else echo "$LEGACY"; fi
}
'''
        self.trace.write_text('')
        self.fx.log.write_text('')
        env = dict(os.environ, TRACE=str(self.trace), PRIMARY=selection, LEGACY=core)
        result = subprocess.run(['bash', '-c', setup + block, '_', self.fx.runners,
                                 fixtures.HELPER, self.fx.log, '_', rom],
                                env=env, text=True, capture_output=True)
        log = self.fx.log.read_text()
        self.assertEqual(result.returncode, 0, result.stderr + log)
        return log

    def test_auto_defers_only_umu_system_modules_and_does_not_infer_a_bottle(self):
        fx = self.fx
        # Mixed links in the same game are not evidence of which runner to use.
        other = fx.source / fixtures.WINDOWS / 'system32/second.dll'
        other.symlink_to(fx.module(fx.second, 'system32/second.dll'))
        classic = fx.module(fx.runners / 'classic', 'system32/classic.dll')
        resource = fx.first / 'files/resources.bin'
        resource.write_bytes(b'private resource')
        for selected, core in (('', ''), ('auto', ''), ('AUTO', 'auto')):
            with self.subTest(selected=selected, core=core):
                rom = fx.root / f'Title [{fx.first.name}] {selected}.wine'
                shutil.copytree(fx.source, rom, symlinks=True)
                directory = (rom / self.relative).parent
                (directory / classic.name).symlink_to(classic)
                (directory / resource.name).symlink_to(resource)
                marker = self.bottles / fx.first.name / (rom.name + '.wine') / fixtures.WINDOWS / resource.name
                marker.parent.mkdir(parents=True)
                marker.symlink_to(resource)
                log = self.guard(rom, selected, core)
                self.assertIn('isolation_modules_deferred_to_wrapper=auto', log)
                self.assertNotIn('isolation_selected_runner=', log)
                self.assertTrue(marker.is_symlink())
                for module in (self.original, other.resolve(strict=True)):
                    link = directory / module.name
                    self.assertTrue(link.is_symlink())
                    self.assertEqual(link.resolve(strict=True), module)
                for item in (classic, resource):
                    detached = directory / item.name
                    self.assertFalse(detached.is_symlink())
                    self.assertFalse(detached.samefile(item))
                    self.assertEqual(detached.read_bytes(), item.read_bytes())

    def test_legacy_core_selects_only_its_own_bottle_for_all_supported_formats(self):
        fx = self.fx
        resource = fx.first / 'files/resource.bin'
        resource.write_bytes(b'private resource')
        for extension, primary in (('PC', 'auto'), ('wine', ''), ('wsquashfs', 'auto'), ('wtgz', '')):
            with self.subTest(extension=extension):
                rom = fx.root / 'Sub folder' / ('Title [EN].' + extension)
                rom.mkdir(parents=True)
                for runner in (fx.first, fx.second):
                    bottle = self.bottles / runner.name / (rom.name + '.wine')
                    shutil.copytree(fx.source, bottle, symlinks=True)
                    (bottle / fixtures.WINDOWS / resource.name).symlink_to(resource)
                log = self.guard(str(rom) + '/', primary, fx.second.name)
                expected = [f'windows["{rom.name}"].{key} windows.{key} global.{key}'
                            for key in ('wine-runner', 'core')]
                self.assertEqual(self.trace.read_text().splitlines(), expected)
                self.assertIn(f'isolation_modules_deferred_to_wrapper={fx.second.name}', log)
                for runner in (fx.first, fx.second):
                    bottle = self.bottles / runner.name / (rom.name + '.wine')
                    self.assertTrue((bottle / self.relative).is_symlink())
                    self.assertEqual((bottle / fixtures.WINDOWS / 'resource.bin').is_symlink(),
                                     runner == fx.first)

    def test_explicit_classic_and_mismatched_wrappers_keep_full_isolation(self):
        fx = self.fx
        for index, outdated in enumerate((None, 'bin/wine', 'umu-batocera/prefix-isolation.py')):
            with self.subTest(outdated=outdated):
                runner = fx.runners / (f'old-{index}-UMU' if outdated else 'classic')
                shutil.copytree(fx.second, runner, symlinks=True)
                if outdated:
                    (runner / outdated).write_text('older integration')
                rom = fx.root / (runner.name + '.wine')
                shutil.copytree(fx.source, rom, symlinks=True)
                log = self.guard(rom, runner.name, fx.first.name)
                self.assertEqual(len(self.trace.read_text().splitlines()), 1)
                self.assertIn('isolation_selected_runner=' + runner.name, log)
                self.assertNotIn('isolation_modules_deferred_to_wrapper=', log)
                detached = rom / self.relative
                replacement = runner / 'files/lib/wine/x86_64-windows/shared.dll'
                self.assertFalse(detached.is_symlink())
                self.assertFalse(detached.samefile(replacement))
                self.assertEqual(detached.read_bytes(), replacement.read_bytes())
