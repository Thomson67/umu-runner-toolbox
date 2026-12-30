"""Read-only prefix and runner comparisons through the public diagnostic CLI."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

if __package__:
    from . import test_runner_switch as fixtures
    from .test_spool_modules import PRINT_LINKS, X86, X64
else:
    import test_runner_switch as fixtures
    from test_spool_modules import PRINT_LINKS, X86, X64


CLI = fixtures.TOOL / 'helpers/diagnose-runner-links.py'


def snapshot(root):
    """Include dangling symlinks, untouched saves and inode replacement."""
    state = {}
    for path in root.rglob('*'):
        info = path.lstat()
        data = (path.readlink() if path.is_symlink() else
                path.read_bytes() if path.is_file() else None)
        state[path.relative_to(root)] = (info.st_ino, info.st_mode, info.st_mtime_ns, data)
    return state


class RunnerDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        # The archive producer is no longer installed. Its absolute links
        # must still resolve against both installed runners in the simulation.
        old = fx.first
        fx.first = old.rename(fx.runners / 'GE-Proton11-16-UMU')
        for runner in (fx.first, fx.second):
            copier = Path('umu-batocera/prefix-copy.py')
            shutil.copy2(fixtures.TOOL / 'overlay' / copier, runner / copier)
            windows = runner / 'files/share/default_pfx' / fixtures.WINDOWS
            for rel in PRINT_LINKS:
                for lib, machine in ((X86, 0x14c), (X64, 0x8664)):
                    module = runner / lib / rel.name
                    module.write_bytes(fixtures.pe(machine, runner.name + rel.name))
                link = windows / rel
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(os.path.relpath(runner / X86 / rel.name, link.parent))
        for rel in PRINT_LINKS:
            link = fx.source / fixtures.WINDOWS / rel
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(old / X86 / rel.name)
        (fx.root / 'saves').mkdir()
        (fx.root / 'saves/slot.sav').write_bytes(b'progress')
        (fx.source / 'drive_c/users').symlink_to(fx.root / 'saves')

    def check_cli(self, expected, prefix=None):
        self.assertTrue(CLI.is_file())
        fx = self.fx
        args = [sys.executable, '-IB', CLI, '--runners', fx.runners, '--lang', 'en']
        if prefix is not None:
            args.extend(['--prefix', prefix])
        before = snapshot(fx.root)
        result = subprocess.run(args, text=True, capture_output=True, timeout=15)
        self.assertEqual(before, snapshot(fx.root))
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stdout + result.stderr)
        return result.stdout

    def test_templates_and_both_game_views_accept_32_bit_print_modules(self):
        fx = self.fx
        mounted = fx.root / 'Street Fighter 6.wsquashfs'
        shutil.copytree(fx.source, mounted, symlinks=True)
        for prefix in (None, fx.source, mounted):
            with self.subTest(prefix=prefix):
                report = self.check_cli(0, prefix)
                for runner in (fx.first, fx.second):
                    self.assertIn(runner.name, report)

    def test_wrong_abi_in_game_is_reported_by_path(self):
        fx = self.fx
        rel = PRINT_LINKS[-1]
        link = fx.source / fixtures.WINDOWS / rel
        link.unlink()
        link.symlink_to(fx.first / X64 / rel.name)
        report = self.check_cli(1, fx.source)
        self.assertIn(str(rel), report)
        self.assertIn(fx.second.name, report)

    def test_template_mismatch_is_reported_without_game_prefix(self):
        fx = self.fx
        rel = PRINT_LINKS[0]
        link = fx.first / 'files/share/default_pfx' / fixtures.WINDOWS / rel
        link.unlink()
        link.symlink_to(fx.first / X64 / rel.name)
        report = self.check_cli(1)
        self.assertIn(str(rel), report)
        self.assertIn(fx.first.name, report)

    def test_empty_game_or_invalid_archive_is_incomplete(self):
        directory = self.fx.root / 'Empty.wine'
        (directory / fixtures.WINDOWS).mkdir(parents=True)
        self.check_cli(2, directory)
        archive = self.fx.root / 'Invalid.wsquashfs'
        archive.write_bytes(b'Invalid archive')
        self.check_cli(2, archive)

    def test_missing_template_is_incomplete(self):
        shutil.rmtree(self.fx.second / 'files/share/default_pfx')
        self.assertIn(self.fx.second.name, self.check_cli(2))

    def test_different_installed_integration_is_incomplete(self):
        (self.fx.second / 'umu-batocera/prefix-copy.py').write_text('raise RuntimeError("foreign")\n')
        self.assertIn(self.fx.second.name, self.check_cli(2, self.fx.source))

    def test_old_template_loss_is_simulated_without_removing_it(self):
        fx = self.fx
        rel = Path('system32/wbem/provider.dll')
        fx.module(fx.first, rel)
        report = self.check_cli(1)
        self.assertIn('RISK ' + str(rel), report)
        self.assertTrue((fx.first / 'files/share/default_pfx' / fixtures.WINDOWS / rel).is_symlink())

    def test_repair_after_runner_removal_retains_nonstandard_module_provenance(self):
        fx = self.fx
        rel = Path('system32/wbem/wmic.exe')
        replacement = fx.module(fx.second, rel)
        link = fx.source / fixtures.WINDOWS / rel
        link.parent.mkdir(parents=True)
        link.symlink_to(fx.runners / 'uninstalled-UMU' / X64 / rel.name)
        (fx.source / 'user.reg').write_text('previous session')
        fx.guard(fx.second, compressed=False)
        self.assertTrue(link.is_symlink())
        fx.session(fx.second)
        self.assertEqual(link.readlink(), replacement)
        self.assertEqual((fx.runtime / fixtures.WINDOWS / rel).read_bytes(), replacement.read_bytes())
