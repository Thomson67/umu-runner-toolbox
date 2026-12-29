"""Run the real guard, launcher isolation and return mirror on synthetic runners."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / 'toolbox'
HELPER = TOOL / 'overlay/umu-batocera/prefix-isolation.py'
WRAPPER = (TOOL / 'overlay/bin/wine').read_text()
GUARD = (TOOL / 'hooks/runner-guard.sh').read_text()
ARCH = {'system32': ('x86_64-windows', 0x8664), 'syswow64': ('i386-windows', 0x14c)}
WINDOWS = Path('drive_c/windows')


def pe(machine, label):
    return (b'MZ' + bytes(58) + (64).to_bytes(4, 'little') + b'PE\0\0'
            + machine.to_bytes(2, 'little') + label.encode())


class RunnerSwitchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runners = self.root / 'custom'
        self.first = self.runners / 'GE-Proton11-20-UMU'
        self.second = self.runners / 'GE-Proton10-25-UMU'
        self.source = self.root / 'A game.wine'
        self.runtime = self.root / 'materialized-prefixes/game-123'
        self.log = self.root / 'runner.log'
        for runner in (self.first, self.second):
            for name in ('bin/wine', 'umu-batocera/prefix-isolation.py'):
                (runner / name).parent.mkdir(parents=True)
                shutil.copy2(TOOL / 'overlay' / name, runner / name)
            for directory in ARCH:
                for core in ('ntdll.dll', 'kernel32.dll'):
                    self.module(runner, directory + '/' + core)
        (self.source / 'drive_c/game').mkdir(parents=True)
        (self.source / 'drive_c/game/example.exe').write_bytes(b'game')
        (self.source / 'system.reg').write_text('registry')
        self.module(self.second, 'system32/shared.dll')
        self.module(self.second, 'syswow64/shared.dll')
        self.link('system32/shared.dll')
        self.link('syswow64/shared.dll')
        self.old = self.link('system32/winepipewire.drv')

    def module(self, runner, rel):
        rel = Path(rel)
        directory = rel.parts[0]
        if directory == 'Microsoft.NET':
            directory = {'Framework': 'syswow64', 'Framework64': 'system32'}[rel.parts[1]]
        arch, machine = ARCH[directory]
        module = runner / 'files/lib/wine' / arch / rel.name
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_bytes(pe(machine, runner.name + rel.name))
        default = runner / 'files/share/default_pfx' / WINDOWS / rel
        default.parent.mkdir(parents=True, exist_ok=True)
        default.symlink_to(os.path.relpath(module, default.parent))
        return module

    def link(self, rel):
        link = self.source / WINDOWS / rel
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(self.module(self.first, rel))
        return link

    def guard(self, runner, compressed):
        part = GUARD[GUARD.index('    # Detach old runner DLL links'):]
        part = part[:part.index('    ;;')].replace(
            '/userdata/system/wine-bottles/windows', str(self.root / 'bottles'))
        rom = self.source
        if compressed:
            rom = self.root / 'A game.wsquashfs'
            self.source = self.root / 'bottles' / runner.name / (rom.name + '.wine')
            self.source.parent.mkdir(parents=True)
            (self.root / 'A game.wine').rename(self.source)
        init = '''set -eu
ROOT="$1"; HELPER="$2"; LOG="$3"
log() { echo "$*" >>"$LOG"; }
batocera-settings-get() { echo "$RUNNER"; }
'''
        subprocess.run(['bash', '-c', init + part, '_', self.runners, HELPER, self.log, '_', rom],
                       env=dict(os.environ, RUNNER=runner.name), check=True)
        self.assertIn('isolation_modules_deferred_to_wrapper=', self.log.read_text())
        self.assertTrue((self.source / WINDOWS / 'system32/shared.dll').is_symlink())

    def session(self, runner, compressed=False):
        if self.runtime.exists():
            shutil.rmtree(self.runtime)
        shutil.copytree(self.source, self.runtime, symlinks=True)
        isolate = WRAPPER[WRAPPER.index('isolate_application_prefix() {'):
                          WRAPPER.index('if ! isolate_application_prefix;')]
        persist = WRAPPER[WRAPPER.index('persist_split_wine_prefix() {'):
                          WRAPPER.index('# v3.9.2: every materialized-prefix session')]
        persist = persist.replace('/userdata/system/umu/materialized-prefixes/', str(self.runtime.parent) + '/')
        persist = persist.replace('/run/wine/*.wsquashfs', '"$ORIGINAL_PREFIX_CANON"')
        script = '''set -eu
log() { echo "$*" >>"$LOG"; }
is_prefix_root() { test -f "$1/system.reg"; }
findmnt() { echo overlay; }
RUNTIME_TRACKED=1
RUNTIME_HELPER=/dev/null
UMU_DIRECT_GAME_ENABLED=0
PREFIX="$MATERIALIZED_PREFIX"
EMBEDDED_PREFIX="$PREFIX"
PFX_BIND_SOURCE="$PREFIX"
GAME_DIR=game
''' + isolate + persist + '''
isolate_application_prefix
# Model an interrupted copy being reused before the final sync.
isolate_application_prefix
printf 'progress' >"$PREFIX/user.reg"
if [ "$RUN_NUMBER" = 1 ]; then
    rm "$PREFIX/drive_c/windows/obsolete.txt"
    printf 'customized' >"$PREFIX/drive_c/windows/syswow64/shared.dll"
fi
persist_split_wine_prefix
'''
        env = dict(os.environ, RUNNER_DIR=str(runner), ORIGINAL_PREFIX_CANON=str(self.source),
                   MATERIALIZED_PREFIX=str(self.runtime), WINE_SPLIT_PREFIX=str(int(not compressed)),
                   COMPRESSED_OVERLAY=str(int(compressed)), LOG=str(self.log),
                   RUN_NUMBER='2' if (self.source / 'user.reg').exists() else '1')
        result = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + self.log.read_text())

    def switch(self, compressed):
        optional = ['system32/winepipewire.drv', 'system32/drivers/dxgkrnl.sys',
                    'syswow64/DriverStore/FileRepository/igd_faux.inf_1/igd10iumd64.dll',
                    'syswow64/l3codecx.ax', 'system32/desk.cpl', 'system32/umu.exe']
        for rel in optional[1:]:
            self.link(rel)
        (self.source / WINDOWS / 'obsolete.txt').write_text('temporary')
        snapshot = {p: p.read_bytes() for p in self.runners.rglob('*') if p.is_file()}
        self.guard(self.second, compressed)
        for runner in (self.second, self.first, self.second):
            self.session(runner, compressed)
            for rel in optional:
                original = self.source / WINDOWS / rel
                self.assertTrue(original.is_symlink())
                private = self.runtime / WINDOWS / rel
                if runner == self.second:
                    self.assertFalse(os.path.lexists(private))
                else:
                    self.assertFalse(private.is_symlink())
                    self.assertEqual(private.read_bytes(), original.read_bytes())
            self.assertTrue((self.source / WINDOWS / 'system32/shared.dll').is_symlink())
            shared = self.runtime / WINDOWS / 'system32/shared.dll'
            self.assertFalse(shared.is_symlink())
            self.assertEqual(shared.read_bytes(), pe(0x8664, runner.name + 'shared.dll'))
            self.assertEqual((self.source / WINDOWS / 'syswow64/shared.dll').read_text(), 'customized')
            self.assertFalse((self.source / WINDOWS / 'obsolete.txt').exists())
            self.assertEqual((self.source / 'user.reg').read_text(), 'progress')
            self.assertEqual((self.source / 'drive_c/game/example.exe').read_bytes(), b'game')
        self.assertIn('prefix_omitted_modules=6', self.log.read_text())
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.runners.rglob('*') if p.is_file()})

    def test_round_trip_wine(self):
        self.switch(False)

    def test_round_trip_merged_archive(self):
        self.switch(True)

    def test_dotnet_framework_round_trip(self):
        # Two .NET versions reference the same Wine binary for each ABI.
        self.old.unlink()
        rels = [f'Microsoft.NET/{framework}/{version}/wminet_utils.dll'
                for framework in ('Framework', 'Framework64')
                for version in ('v2.0.50727', 'v4.0.30319')]
        for rel in rels:
            self.link(rel)
        local = self.source / WINDOWS / 'Microsoft.NET/Framework/v3.5/wminet_utils.dll'
        local.parent.mkdir()
        local.write_bytes(b'local .NET install')
        (self.source / WINDOWS / 'obsolete.txt').touch()
        self.guard(self.second, compressed=False)
        for runner in (self.second, self.first):
            self.session(runner)
            for rel in rels:
                original = self.source / WINDOWS / rel
                private = self.runtime / WINDOWS / rel
                self.assertTrue(original.is_symlink())
                if runner == self.second:
                    self.assertFalse(os.path.lexists(private))
                else:
                    self.assertFalse(private.is_symlink())
                    self.assertEqual(private.read_bytes(), original.read_bytes())
            self.assertEqual(local.read_bytes(), b'local .NET install')
        self.assertIn('prefix_omitted_modules=4', self.log.read_text())

    def test_dotnet_replacement_is_preferred_and_architecture_is_checked(self):
        rel = 'Microsoft.NET/Framework64/v4.0.30319/other.dll'
        self.link(rel)
        replacement = self.module(self.second, rel)
        shutil.copytree(self.source, self.runtime, symlinks=True)
        data = replacement.read_bytes()
        replacement.write_bytes(pe(0x14c, 'wrong'))
        self.assertNotEqual(self.invoke(self.runtime, '--materialized').returncode, 0)
        private = self.runtime / WINDOWS / rel
        self.assertTrue(private.is_symlink())
        replacement.write_bytes(data)
        result = self.invoke(self.runtime, '--materialized')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(private.read_bytes(), data)
        self.assertFalse(private.samefile(replacement))

    def test_dotnet_does_not_cover_unrelated_or_wrong_architecture_paths(self):
        shutil.copytree(self.source, self.runtime, symlinks=True)
        module = self.module(self.first, 'Microsoft.NET/Framework64/v4.0.30319/other.dll')
        for rel in ('Framework/v4.0.30319', 'Framework64/assets', 'Framework64/v4.0.30319/app',
                    'Framework64/v4.0.30319.bak', 'SomethingElse/v2.0.50727'):
            with self.subTest(path=rel):
                link = self.runtime / WINDOWS / 'Microsoft.NET' / rel / module.name
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(module)
                attempt = self.invoke(self.runtime, '--materialized')
                self.assertIn('no compatible module', attempt.stderr)
                self.assertTrue(link.is_symlink())
                link.unlink()

    def test_extra_location_requires_exact_old_template_and_no_selected_entry(self):
        relative = WINDOWS / 'Resources/Themes/example/example.msstyles'
        module = self.first / 'files/lib/wine/x86_64-windows' / relative.name
        module.write_bytes(pe(0x8664, 'theme'))
        original = self.source / relative
        original.parent.mkdir(parents=True)
        original.symlink_to(module)
        template = self.first / 'files/share/default_pfx' / relative
        template.parent.mkdir(parents=True)
        selected = self.second / 'files/share/default_pfx' / relative
        selected.parent.mkdir(parents=True)
        shutil.copytree(self.source, self.runtime, symlinks=True)
        for issue in ('unknown', 'wrong-template', 'required-by-selected'):
            with self.subTest(issue=issue):
                if issue == 'wrong-template':
                    template.symlink_to(module.with_name('kernel32.dll'))
                elif issue == 'required-by-selected':
                    template.symlink_to(module)
                    selected.symlink_to(selected.parent / 'missing')
                attempt = self.invoke(self.runtime, '--materialized')
                self.assertIn('no compatible module', attempt.stderr)
                self.assertTrue((self.runtime / relative).is_symlink())
                template.unlink(missing_ok=True)
                selected.unlink(missing_ok=True)
        template.symlink_to(os.path.relpath(module, template.parent))
        (self.source / WINDOWS / 'obsolete.txt').touch()
        self.guard(self.second, compressed=False)
        self.session(self.second)
        self.assertFalse(os.path.lexists(self.runtime / relative))
        self.assertTrue(original.is_symlink())
        self.session(self.first)
        self.assertEqual((self.runtime / relative).read_bytes(), module.read_bytes())
        self.assertTrue(original.is_symlink())

    def invoke(self, prefix, *args):
        return subprocess.run([sys.executable, '-I', HELPER, prefix, '--runners', self.runners,
                               '--selected-runner', self.second, *args], capture_output=True, text=True)

    def test_direct_prefix_stays_strict(self):
        for args in ([], ['--materialized']):
            result = self.invoke(self.source, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(self.old.is_symlink())

    def test_removed_previous_runner_and_new_native_file(self):
        shutil.copytree(self.source, self.runtime, symlinks=True)
        shutil.rmtree(self.first)
        attempt = self.invoke(self.runtime, '--materialized')
        self.assertEqual(attempt.returncode, 0, attempt.stderr)
        self.assertIn('prefix_omitted_modules=1', attempt.stdout)
        regenerated = self.runtime / WINDOWS / 'system32' / self.old.name
        self.assertFalse(os.path.lexists(regenerated))
        regenerated.write_bytes(b'privately installed')
        sync = WRAPPER.split("<<'PREFIX_RETURN_SYNC'\n", 1)[1].split('\nPREFIX_RETURN_SYNC\n', 1)[0]
        subprocess.run([sys.executable, '-I', '-', self.runtime, self.source, 'game', '', '[]', self.second],
                       input=sync, text=True, check=True, capture_output=True)
        self.assertFalse(self.old.is_symlink())
        self.assertEqual(self.old.read_bytes(), b'privately installed')
        self.assertFalse(self.first.exists())

    def test_same_runner_missing_link_is_never_an_optional_foreign_module(self):
        shutil.copytree(self.source, self.runtime, symlinks=True)
        missing = self.runtime / WINDOWS / 'system32/current.dll'
        missing.symlink_to(self.second / 'files/lib/wine/x86_64-windows/current.dll')
        result = self.invoke(self.runtime, '--materialized')
        self.assertIn('broken runner file link', result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((missing.parent / self.old.name).is_symlink())

    def test_absence_does_not_mask_invalid_targets_or_partial_install(self):
        shutil.copytree(self.source, self.runtime, symlinks=True)
        valid = self.link('system32/other.dll')
        other = self.runtime / WINDOWS / 'system32/other.dll'
        other.symlink_to(valid.readlink())
        lib = self.second / 'files/lib/wine/x86_64-windows'
        candidate = lib / 'other.dll'
        default = self.second / 'files/share/default_pfx' / WINDOWS / 'system32/other.dll'
        for issue in ('wrong-bitness', 'invalid', 'redirected', 'dangling', 'default', 'no-core'):
            with self.subTest(issue=issue):
                if issue == 'wrong-bitness':
                    candidate.write_bytes(pe(0x14c, 'wrong'))
                elif issue == 'invalid':
                    candidate.write_bytes(b'bad PE')
                elif issue == 'redirected':
                    candidate.symlink_to(valid.readlink())
                elif issue == 'dangling':
                    candidate.symlink_to(lib / 'missing')
                elif issue == 'default':
                    default.symlink_to(candidate)
                else:
                    (lib / 'kernel32.dll').unlink()
                result = self.invoke(self.runtime, '--materialized')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('no compatible module', result.stderr)
                for name in ('shared.dll', 'winepipewire.drv', 'other.dll'):
                    self.assertTrue((other.parent / name).is_symlink())
                candidate.unlink(missing_ok=True)
                default.unlink(missing_ok=True)

    def test_never_omit_misplaced_or_wrong_architecture_module(self):
        shutil.copytree(self.source, self.runtime, symlinks=True)
        for folder in ('system32/app', 'syswow64'):
            dest = self.runtime / WINDOWS / folder / self.old.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(self.old.readlink())
            result = self.invoke(self.runtime, '--materialized')
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(dest.is_symlink())
            self.assertTrue((self.runtime / WINDOWS / 'system32' / self.old.name).is_symlink())
            dest.unlink()
