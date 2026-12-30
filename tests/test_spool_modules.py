"""Cross-runner isolation for the 32-bit print subsystem under System32."""
import os
from pathlib import Path
import shutil
import unittest

if __package__:
    from . import test_runner_switch as fixtures
else:
    import test_runner_switch as fixtures


SPOOL = Path('system32/spool')
PRINT_LINKS = (
    SPOOL / 'drivers/w32x86/3/wineps.drv',
    SPOOL / 'prtprocs/w32x86/wineps.drv',
    SPOOL / 'prtprocs/w32x86/winprint.dll',
)
X86 = Path('files/lib/wine/i386-windows')
X64 = Path('files/lib/wine/x86_64-windows')


class SpoolModuleTests(unittest.TestCase):
    def setUp(self):
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.old.unlink()
        (fx.source / 'user.reg').write_text('previous session')
        # A compressed game can contain these links even when the runner
        # which produced the archive was never installed on this machine.
        self.old = fx.first
        shutil.rmtree(self.old)
        self.selected = fx.second = fx.second.rename(fx.runners / 'GE-Proton11-16-UMU')
        self.install_modules(self.selected)
        for rel in PRINT_LINKS:
            link = fx.source / fixtures.WINDOWS / rel
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(self.old / X86 / rel.name)

    def install_modules(self, runner):
        for lib, machine in ((X86, 0x14c), (X64, 0x8664)):
            for name in ('wineps.drv', 'winprint.dll'):
                module = runner / lib / name
                module.write_bytes(fixtures.pe(machine, runner.name + name))

    def test_removed_runner_then_reinstalled_runner_use_their_own_i386_files(self):
        fx = self.fx
        fx.guard(self.selected, compressed=True)
        for rel in PRINT_LINKS:
            self.assertEqual((fx.source / fixtures.WINDOWS / rel).readlink(), self.old / X86 / rel.name)
        for runner in (self.selected, self.old, self.selected):
            if runner == self.old:
                self.assertFalse(self.old.exists())
                shutil.copytree(self.selected, self.old, symlinks=True)
                self.install_modules(self.old)
            fx.session(runner, compressed=True)
            for rel in PRINT_LINKS:
                private = fx.runtime / fixtures.WINDOWS / rel
                module = runner / X86 / rel.name
                self.assertFalse(private.is_symlink())
                self.assertFalse(private.samefile(module))
                self.assertEqual(private.read_bytes(), module.read_bytes())
                source = fx.source / fixtures.WINDOWS / rel
                self.assertEqual(source.readlink(), self.selected / X86 / rel.name)

    def test_missing_print_processor_is_omitted_only_in_the_working_copy(self):
        fx = self.fx
        rel = PRINT_LINKS[-1]
        for lib in (X86, X64):
            (self.selected / lib / rel.name).unlink()
        fx.guard(self.selected, compressed=True)
        fx.session(self.selected, compressed=True)
        self.assertIn('prefix_omitted_modules=1', fx.log.read_text())
        self.assertFalse(os.path.lexists(fx.runtime / fixtures.WINDOWS / rel))
        self.assertEqual((fx.source / fixtures.WINDOWS / rel).readlink(), self.old / X86 / rel.name)

    def test_misplaced_modules_are_rejected_before_detaching_any_link(self):
        fx = self.fx
        invalid = (
            (PRINT_LINKS[0], X64),
            (PRINT_LINKS[-1], X64),
            (SPOOL / 'drivers/x64/3/wineps.drv', X86),
            (SPOOL / 'prtprocs/x64/winprint.dll', X86),
            (SPOOL / 'other/w32x86/winprint.dll', X86),
            (Path('system32/other/w32x86/winprint.dll'), X86),
        )
        for option in ('--defer-modules', '--materialized'):
            for rel, arch in invalid:
                with self.subTest(option=option, rel=rel):
                    if fx.runtime.exists():
                        shutil.rmtree(fx.runtime)
                    shutil.copytree(fx.source, fx.runtime, symlinks=True)
                    windows = fx.runtime / fixtures.WINDOWS
                    link = windows / rel
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.unlink(missing_ok=True)
                    link.symlink_to(self.old / arch / rel.name)
                    result = fx.invoke(fx.runtime, option)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(str(rel), result.stderr)
                    self.assertTrue(link.is_symlink())
                    self.assertTrue((windows / 'system32/shared.dll').is_symlink())

    def test_wrong_pe_in_selected_i386_directory_prevents_omission(self):
        fx = self.fx
        rel = PRINT_LINKS[-1]
        shutil.copyfile(self.selected / X64 / rel.name, self.selected / X86 / rel.name)
        shutil.copytree(fx.source, fx.runtime, symlinks=True)
        result = fx.invoke(fx.runtime, '--materialized')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(rel), result.stderr)
        for path in PRINT_LINKS:
            self.assertTrue((fx.runtime / fixtures.WINDOWS / path).is_symlink())

    def test_exact_system32_template_is_used_for_32_bit_print_processor(self):
        fx = self.fx
        rel = PRINT_LINKS[-1]
        default = self.selected / 'files/share/default_pfx' / fixtures.WINDOWS
        template = default / rel
        template.parent.mkdir(parents=True)
        other = self.selected / X86 / 'processor.dll'
        other.write_bytes(fixtures.pe(0x14c, 'declared print processor'))
        template.symlink_to(os.path.relpath(other, template.parent))
        # A Win32 System32 fallback would consult this unrelated WoW64 path.
        wrong = default / 'syswow64' / rel.relative_to('system32')
        wrong.parent.mkdir(parents=True)
        wrong.symlink_to(self.selected / X64 / rel.name)
        shutil.copytree(fx.source, fx.runtime, symlinks=True)
        result = fx.invoke(fx.runtime, '--materialized')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((fx.runtime / fixtures.WINDOWS / rel).read_bytes(), other.read_bytes())

    def test_invalid_print_template_cannot_be_bypassed_by_a_valid_library(self):
        fx = self.fx
        rel = PRINT_LINKS[0]
        template = self.selected / 'files/share/default_pfx' / fixtures.WINDOWS / rel
        template.parent.mkdir(parents=True)
        template.symlink_to(self.selected / X64 / rel.name)
        shutil.copytree(fx.source, fx.runtime, symlinks=True)
        result = fx.invoke(fx.runtime, '--materialized')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(rel), result.stderr)
        self.assertTrue((fx.runtime / fixtures.WINDOWS / rel).is_symlink())

    def test_direct_prefix_restores_unchanged_print_links_in_both_architectures(self):
        fx = self.fx
        windows = fx.source / fixtures.WINDOWS
        extra = (Path('System32/Spool/Drivers/x64/3/wineps.drv'),
                 Path('system32/spool/prtprocs/x64/winprint.dll'))
        for rel in extra:
            link = windows / rel
            link.parent.mkdir(parents=True)
            link.symlink_to(os.path.relpath(self.old / X64 / rel.name, link.parent))
        pid = str(os.getpid())
        start = fx.invoke(fx.source, '--session', pid)
        self.assertEqual(start.returncode, 0, start.stderr)
        for rel in PRINT_LINKS + extra:
            module = self.selected / (X86 if rel in PRINT_LINKS else X64) / rel.name
            self.assertFalse((windows / rel).is_symlink())
            self.assertEqual((windows / rel).read_bytes(), module.read_bytes())
        finish = fx.invoke(fx.source, '--finish-session', pid)
        self.assertEqual(finish.returncode, 0, finish.stderr)
        for rel in PRINT_LINKS + extra:
            module = self.selected / (X86 if rel in PRINT_LINKS else X64) / rel.name
            self.assertEqual((windows / rel).readlink(), module)
