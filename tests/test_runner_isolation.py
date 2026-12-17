from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


isolation = module('isolation', 'toolbox/overlay/umu-batocera/prefix-isolation.py')
repair = module('repair', 'toolbox/helpers/repair-runner-dlls.py')


class IsolationTests(unittest.TestCase):
    def test_legacy_dll_link_becomes_private_file_from_same_runner_and_arch(self):
        for arch in ('i386-windows', 'x86_64-windows'):
            with self.subTest(arch=arch), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                runners = root / 'runners'
                runner = runners / 'GE-Proton11-7-UMU'
                source = runner / 'files/lib/wine' / arch / 'ddraw.dll'
                source.parent.mkdir(parents=True)
                source.write_bytes(b'original DLL')
                windows = root / 'Game.wine/drive_c/windows/syswow64'
                windows.mkdir(parents=True)
                link = windows / 'ddraw.dll'
                old_target = runner / 'lib/wine' / arch / 'ddraw.dll'
                link.symlink_to(old_target)
                isolation.isolate(root / 'Game.wine', runners)
                self.assertFalse(link.is_symlink())
                self.assertEqual(link.read_bytes(), b'original DLL')
                link.write_bytes(b'private change')
                self.assertEqual(source.read_bytes(), b'original DLL')
                self.assertFalse(old_target.exists())

    def test_broken_dll_without_exact_local_replacement_is_refused(self):
        for layout in ('missing', 'wrong-arch', 'other-runner', 'outside-link', 'wrong-layout'):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                runners = root / 'runners'
                runner = runners / 'GE-Proton11-7-UMU'
                runner.mkdir(parents=True)
                windows = root / 'Game.wine/drive_c/windows/syswow64'
                windows.mkdir(parents=True)
                target = runner / 'lib/wine/i386-windows/ddraw.dll'
                if layout == 'wrong-layout': target = runner / 'elsewhere/ddraw.dll'
                link = windows / 'ddraw.dll'
                link.symlink_to(target)
                candidate = runner / 'files/lib/wine/i386-windows/ddraw.dll'
                if layout == 'wrong-arch':
                    candidate = runner / 'files/lib/wine/x86_64-windows/ddraw.dll'
                if layout == 'other-runner':
                    candidate = runners / 'Other-UMU/files/lib/wine/i386-windows/ddraw.dll'
                candidate.parent.mkdir(parents=True)
                if layout == 'outside-link':
                    outside = root / 'external.dll'
                    outside.write_bytes(b'external')
                    candidate.symlink_to(outside)
                elif layout != 'missing':
                    candidate.write_bytes(b'different DLL')
                with self.assertRaisesRegex(ValueError, 'broken runner file link'):
                    isolation.isolate(root / 'Game.wine', runners)
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.readlink(), target)

    def pe(self, machine):
        content = bytearray(134)
        content[:2] = b'MZ'
        content[60:64] = (128).to_bytes(4, 'little')
        content[128:132] = b'PE\0\0'
        content[132:134] = machine.to_bytes(2, 'little')
        return bytes(content)

    def test_removed_runner_links_use_selected_runner_same_file_and_arch_privately(self):
        for arch, machine in [('i386-windows', 0x14c), ('x86_64-windows', 0x8664)]:
            for layout in ('lib/wine', 'files/lib/wine', 'dist/lib/wine'):
                for name in ('winhlp32.exe', 'ddraw.dll', 'light.msstyles', 'theme.drv', 'control.cpl', 'device.sys', 'filter.acm', 'component.ocx', 'module.other'):
                    with self.subTest(arch=arch, layout=layout, name=name), tempfile.TemporaryDirectory() as folder:
                        root = Path(folder); runners = root / 'runners'
                        selected = runners / 'GE-Proton11-7-UMU'
                        replacement = selected / 'files/lib/wine' / arch / name
                        replacement.parent.mkdir(parents=True); replacement.write_bytes(self.pe(machine))
                        replacement.chmod(0o555)
                        prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
                        previous = runners / 'GE-Proton11-6-UMU' / layout / arch / name
                        link = windows / name; link.symlink_to(previous)
                        saves = root / 'saves'; saves.mkdir()
                        savedir = prefix / 'drive_c/save'; savedir.symlink_to(saves)
                        output = io.StringIO()
                        with redirect_stdout(output): isolation.isolate(prefix, runners, selected)
                        self.assertFalse(link.is_symlink())
                        self.assertEqual(link.read_bytes(), self.pe(machine))
                        self.assertTrue(link.stat().st_mode & 0o200)
                        link.write_bytes(b'private migration')
                        self.assertEqual(replacement.read_bytes(), self.pe(machine))
                        self.assertEqual(replacement.stat().st_mode & 0o777, 0o555)
                        self.assertFalse(previous.exists())
                        self.assertTrue(savedir.is_symlink())
                        self.assertIn('prefix_repaired_link=', output.getvalue())
                        self.assertIn(str(previous), output.getvalue())

    def media_prefix(self, root, old_installed=False):
        runners = root / 'runners'
        selected = runners / 'current'
        prefix = root / 'Game.wine'
        for directory, arch, machine in [('system32', 'x86_64-windows', 0x8664),
                                         ('syswow64', 'i386-windows', 0x14c)]:
            lib = selected / 'files/lib/wine' / arch
            lib.mkdir(parents=True)
            (lib / 'winedmo.dll').write_bytes(self.pe(machine))
            default = selected / 'files/share/default_pfx/drive_c/windows' / directory
            default.mkdir(parents=True)
            (default / 'winedmo.dll').symlink_to('../../../../../lib/wine/' + arch + '/winedmo.dll')
            win = prefix / 'drive_c/windows' / directory
            win.mkdir(parents=True)
            previous = runners / 'previous/files/lib/wine' / arch / 'winegstreamer.dll'
            if old_installed:
                previous.parent.mkdir(parents=True)
                previous.write_bytes(b'old media')
            (win / 'winegstreamer.dll').symlink_to(previous)
        return prefix, runners, selected

    def test_media_links_retired_on_winedmo_runner_with_or_without_previous_runner(self):
        for old in (True, False):
            with self.subTest(old=old), tempfile.TemporaryDirectory() as folder:
                prefix, runners, selected = self.media_prefix(Path(folder), old)
                windows = prefix / 'drive_c/windows'
                unrelated = windows / 'winegstreamer.dll'
                unrelated.write_bytes(b'local')
                output = io.StringIO()
                with redirect_stdout(output):
                    isolation.isolate(prefix, runners, selected)
                    isolation.isolate(prefix, runners, selected)
                self.assertEqual(output.getvalue().count('prefix_removed_stale_media_link='), 2)
                for directory in ('system32', 'syswow64'):
                    self.assertEqual(list((windows / directory).iterdir()), [])
                    default = selected / 'files/share/default_pfx/drive_c/windows' / directory
                    self.assertTrue((default / 'winedmo.dll').is_file())
                previous = list((runners / 'previous').rglob('winegstreamer.dll'))
                self.assertEqual([x.read_bytes() for x in previous], [b'old media'] * (2 if old else 0))
                self.assertEqual(unrelated.read_bytes(), b'local')

    def test_existing_media_replacement_is_used_before_retiring_link(self):
        with tempfile.TemporaryDirectory() as folder:
            prefix, runners, selected = self.media_prefix(Path(folder), True)
            dll = selected / 'files/lib/wine/x86_64-windows/winegstreamer.dll'
            dll.write_bytes(self.pe(0x8664))
            isolation.isolate(prefix, runners, selected)
            repaired = prefix / 'drive_c/windows/system32/winegstreamer.dll'
            self.assertEqual(repaired.read_bytes(), dll.read_bytes())
            self.assertFalse(repaired.is_symlink())
            self.assertFalse(repaired.samefile(dll))

    def test_missing_media_link_keeps_preflight_strict(self):
        for reason in ('no-default', 'wrong-arch', 'broken-default', 'bad-gstreamer',
                       'old-layout', 'wrong-dir', 'other-dll', 'same-runner', 'no-runner'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as folder:
                prefix, runners, selected = self.media_prefix(Path(folder))
                win = prefix / 'drive_c/windows/system32'
                link = win / 'winegstreamer.dll'
                lib = selected / 'files/lib/wine/x86_64-windows'
                default = selected / 'files/share/default_pfx/drive_c/windows/system32'
                if reason == 'no-default':
                    (default / 'winedmo.dll').unlink()
                elif reason == 'wrong-arch':
                    (lib / 'winedmo.dll').write_bytes(self.pe(0x14c))
                elif reason == 'broken-default':
                    (default / link.name).symlink_to(lib / link.name)
                elif reason == 'bad-gstreamer':
                    (lib / link.name).write_bytes(b'invalid')
                elif reason == 'old-layout':
                    link.unlink()
                    link.symlink_to(runners / 'previous/other/winegstreamer.dll')
                elif reason == 'wrong-dir':
                    link.rename(win.parent / link.name)
                elif reason == 'other-dll':
                    (win / 'unknown.dll').symlink_to(runners / 'previous/files/lib/wine/x86_64-windows/unknown.dll')
                elif reason == 'same-runner':
                    link.unlink()
                    link.symlink_to(lib / link.name)
                elif reason == 'no-runner':
                    selected = None
                links = {p: p.readlink() for p in win.parent.rglob('*.dll')}
                with self.assertRaisesRegex(ValueError, 'broken runner file link'):
                    isolation.isolate(prefix, runners, selected)
                for path, target in links.items():
                    self.assertEqual(path.readlink(), target)

    def test_existing_foreign_module_wrong_selected_arch_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            prefix, runners, selected = self.media_prefix(Path(folder), True)
            lib = selected / 'files/lib/wine/x86_64-windows'
            (lib / 'winegstreamer.dll').write_bytes(self.pe(0x14c))
            with self.assertRaisesRegex(ValueError, 'no compatible module'):
                isolation.isolate(prefix, runners, selected)
            self.assertTrue((prefix / 'drive_c/windows/system32/winegstreamer.dll').is_symlink())

    def test_existing_foreign_font_prefers_selected_private_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runners = root / 'custom'
            selected = runners / 'current'
            font = selected / 'files/share/fonts/example.ttf'
            font.parent.mkdir(parents=True)
            font.write_bytes(b'OTTOnew')
            previous = runners / 'old/share/fonts/example.ttf'
            previous.parent.mkdir(parents=True)
            previous.write_bytes(b'OTTOold')
            prefix = root / 'Test.wine'
            link = prefix / 'drive_c/windows/Fonts/example.ttf'
            link.parent.mkdir(parents=True)
            link.symlink_to(previous)
            isolation.isolate(prefix, runners, selected)
            self.assertEqual(link.read_bytes(), b'OTTOnew')
            self.assertFalse(link.samefile(font))
            self.assertEqual(previous.read_bytes(), b'OTTOold')

    def test_x64_legacy_library_directory_in_both_directions(self):
        for old, new in [('lib64','lib'), ('lib','lib64')]:
            with self.subTest(old=old), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                runners = root / 'custom'
                selected = runners / 'new'
                module = selected / 'files' / new / 'wine/x86_64-windows/ddraw.dll'
                module.parent.mkdir(parents=True)
                module.write_bytes(self.pe(0x8664))
                prefix = root / 'Example.wine'
                link = prefix / 'drive_c/windows/system32/ddraw.dll'
                link.parent.mkdir(parents=True)
                link.symlink_to(runners / 'old' / old / 'wine/x86_64-windows/ddraw.dll')
                isolation.isolate(prefix, runners, selected)
                self.assertEqual(link.read_bytes(), self.pe(0x8664))
                self.assertFalse(link.samefile(module))

    def test_scan_counts_absolute_and_relative_links_without_modifications(self):
        import os
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            runners = root/'custom'
            installed = runners/'current runner/files/valid.dll'
            installed.parent.mkdir(parents=True)
            installed.write_bytes(b'original')
            prefix = root / 'Example.wine'
            windows = prefix / 'drive_c/windows'
            windows.mkdir(parents=True)
            relative = windows/'relative.dll'
            relative.symlink_to(os.path.relpath(installed, windows))
            (windows/'missing.dll').symlink_to(runners/'removed/files/missing.dll')
            saves = root/'saves'
            saves.mkdir()
            (saves/'untouched').symlink_to(installed)
            (windows/'other').symlink_to(saves)
            result = subprocess.run(['python3', '-I', isolation.__file__, '--scan',
                                     prefix,'--runners',runners], text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ['1 0 current runner', '1 1 removed'])
            self.assertTrue(relative.is_symlink())
            self.assertTrue((windows/'missing.dll').is_symlink())
            self.assertTrue((saves/'untouched').is_symlink())
            self.assertEqual(installed.read_bytes(), b'original')

    def test_theme_resource_link_in_nested_windows_directory_is_repaired(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; selected = runners / 'GE-Proton11-7-UMU'
            replacement = selected / 'files/lib/wine/x86_64-windows/light.msstyles'
            replacement.parent.mkdir(parents=True); replacement.write_bytes(self.pe(0x8664))
            prefix = root / 'Game.wine'
            theme = prefix / 'drive_c/windows/resources/themes/light/light.msstyles'
            theme.parent.mkdir(parents=True)
            previous = runners / 'GE-Proton11-6-UMU/files/lib/wine/x86_64-windows/light.msstyles'
            theme.symlink_to(previous)
            isolation.isolate(prefix, runners, selected)
            self.assertFalse(theme.is_symlink())
            self.assertEqual(theme.read_bytes(), self.pe(0x8664))
            self.assertEqual(replacement.read_bytes(), self.pe(0x8664))

    def test_stale_fonts_replaced_privately_or_absent_links_removed(self):
        # Reproduce all 18 names from the Warhammer logs, with both font layouts.
        names = ('cour.ttf msyh.ttf tahomabd.ttf msgothic.ttc symbol.ttf marlett.ttf '
                 'webdings.ttf wingding.ttf arialbd.ttf arial.ttf simsun.ttc tahoma.ttf '
                 'nirmala.ttf courbd.ttf malgun.ttf times.ttf georgia.ttf micross.ttf').split()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; selected = runners / 'current'
            fonts = selected / 'files/share/wine/fonts'; fonts.mkdir(parents=True)
            prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'
            destination = windows / 'Fonts'; destination.mkdir(parents=True)
            for index, name in enumerate(names):
                layout = 'share/fonts' if index % 2 else 'files/share/wine/fonts'
                (destination / name).symlink_to(runners / 'removed' / layout / name)
                if index % 3:
                    source = fonts / name
                    source.write_bytes((b'ttcf' if name.endswith('.ttc') else b'\x00\x01\x00\x00') + b'font data')
                    source.chmod(0o444)
            external = root / 'save'; external.mkdir()
            save_link = prefix / 'drive_c/save'; save_link.symlink_to(external)
            output = io.StringIO()
            with redirect_stdout(output): isolation.isolate(prefix, runners, selected)
            for index, name in enumerate(names):
                target = destination / name
                self.assertFalse(target.is_symlink())
                if index % 3:
                    self.assertEqual(target.read_bytes(), (fonts / name).read_bytes())
                    target.write_bytes(b'private font change')
                    self.assertTrue((fonts / name).read_bytes().endswith(b'font data'))
                else:
                    self.assertFalse(target.exists())
            self.assertTrue(save_link.is_symlink())
            self.assertIn('prefix_removed_stale_font_link=', output.getvalue())

    def test_font_repair_remains_narrow_and_preflight_is_atomic(self):
        for invalid in ('unknown-source', 'wrong-name', 'outside-fonts', 'redirected-replacement', 'invalid-font', 'mandatory-dll'):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); runners = root / 'runners'; selected = runners / 'current'
                fonts = selected / 'files/share/fonts'; fonts.mkdir(parents=True)
                prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'
                destination = windows / 'Fonts'; destination.mkdir(parents=True)
                optional = destination / 'absent.ttf'
                optional.symlink_to(runners / 'removed/share/fonts/absent.ttf')
                source = runners / 'removed/share/fonts/arial.ttf'
                link = destination / 'arial.ttf'
                if invalid == 'unknown-source': source = runners / 'removed/elsewhere/arial.ttf'
                if invalid == 'wrong-name': source = source.with_name('other.ttf')
                if invalid == 'outside-fonts': link = windows / 'arial.ttf'
                if invalid == 'mandatory-dll':
                    source = runners / 'removed/files/lib/wine/x86_64-windows/missing.dll'
                    link = windows / 'missing.dll'
                link.symlink_to(source)
                if invalid == 'redirected-replacement':
                    external = root / 'arial.ttf'; external.write_bytes(b'\x00\x01\x00\x00font')
                    (fonts / 'arial.ttf').symlink_to(external)
                if invalid == 'invalid-font': (fonts / 'arial.ttf').write_bytes(b'not a font')
                # A redirected candidate is simply unavailable; its dangling
                # source link may be removed, but it must never be followed.
                if invalid == 'redirected-replacement':
                    isolation.isolate(prefix, runners, selected)
                    self.assertFalse(link.exists()); self.assertFalse(link.is_symlink())
                    self.assertEqual(external.read_bytes(), b'\x00\x01\x00\x00font')
                else:
                    with self.assertRaises(ValueError): isolation.isolate(prefix, runners, selected)
                    self.assertTrue(link.is_symlink()); self.assertTrue(optional.is_symlink())

    def test_guard_passes_per_game_selected_runner_to_real_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; selected = runners / 'current-UMU'
            replacement = selected / 'files/lib/wine/x86_64-windows/winhlp32.exe'
            replacement.parent.mkdir(parents=True); replacement.write_bytes(self.pe(0x8664))
            prefix = root / 'Warhammer [Hidraw].wine'
            windows = prefix / 'drive_c/windows'; (windows / 'Fonts').mkdir(parents=True)
            module_link = windows / 'winhlp32.exe'
            module_link.symlink_to(runners / 'deleted/files/lib/wine/x86_64-windows/winhlp32.exe')
            (windows / 'Fonts/cour.ttf').symlink_to(runners / 'deleted/share/fonts/cour.ttf')
            trace = root / 'trace'
            binaries = root / 'bin'; binaries.mkdir()
            settings = binaries / 'batocera-settings-get'
            settings.write_text('#!/bin/bash\nprintf "%s\\n" "$@" >"$TRACE"\nprintf "current-UMU\\n"\n')
            settings.chmod(0o755)
            guard = (ROOT / 'toolbox/hooks/runner-guard.sh').read_text()
            start = guard.index('    # Detach old runner DLL links')
            stop = guard.index('    ;;', start)
            script = ('set -u\nROOT="$1"; HELPER="$2"; LOG="$3"\nlog() { echo "$*" >>"$LOG"; }\n'
                      + guard[start:stop])
            import os
            env = dict(os.environ, TRACE=str(trace), PATH=str(binaries) + ':' + os.environ['PATH'])
            log = root / 'guard.log'
            result = subprocess.run(['bash', '-c', script, '_', str(runners),
                                     str(ROOT / 'toolbox/overlay/umu-batocera/prefix-isolation.py'),
                                     str(log), 'unused', str(prefix)], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr + log.read_text())
            self.assertEqual(module_link.read_bytes(), self.pe(0x8664))
            self.assertFalse((windows / 'Fonts/cour.ttf').is_symlink())
            self.assertEqual(trace.read_text().splitlines()[0], f'windows["{prefix.name}"].wine-runner')
            self.assertIn('isolation_selected_runner=current-UMU', log.read_text())

    def test_all_unresolved_links_are_reported_before_any_repair(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; selected = runners / 'current'
            candidate = selected / 'files/lib/wine/x86_64-windows/light.msstyles'
            candidate.parent.mkdir(parents=True); candidate.write_bytes(self.pe(0x8664))
            prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
            repairable = windows / 'light.msstyles'
            repairable.symlink_to(runners / 'deleted/files/lib/wine/x86_64-windows/light.msstyles')
            for name in ('missing1.dll', 'missing2.exe'):
                (windows / name).symlink_to(runners / 'deleted/files/lib/wine/x86_64-windows' / name)
            with self.assertRaises(ValueError) as caught:
                isolation.isolate(prefix, runners, selected)
            self.assertIn('2 unresolved entries', str(caught.exception))
            self.assertIn('missing1.dll', str(caught.exception))
            self.assertIn('missing2.exe', str(caught.exception))
            self.assertTrue(repairable.is_symlink())
            self.assertFalse(list(windows.glob('.umu-detach-*')))

    def test_theme_architecture_is_validated_despite_its_extension(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; selected = runners / 'current'
            candidate = selected / 'files/lib/wine/x86_64-windows/light.msstyles'
            candidate.parent.mkdir(parents=True); candidate.write_bytes(self.pe(0x14c))
            prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
            theme = windows / 'light.msstyles'
            theme.symlink_to(runners / 'deleted/files/lib/wine/x86_64-windows/light.msstyles')
            with self.assertRaisesRegex(ValueError, 'broken runner file link'):
                isolation.isolate(prefix, runners, selected)
            self.assertTrue(theme.is_symlink())

    def test_selected_fallback_refuses_unknown_layout_wrong_arch_and_redirected_files(self):
        for invalid in ('wrong-arch', 'invalid-pe', 'outside-link', 'unknown-layout', 'wrong-name', 'absent'):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); runners = root / 'runners'; selected = runners / 'current'
                replacement = selected / 'files/lib/wine/i386-windows/winhlp32.exe'
                replacement.parent.mkdir(parents=True)
                if invalid == 'outside-link':
                    outside = root / 'outside.exe'; outside.write_bytes(self.pe(0x14c))
                    replacement.symlink_to(outside)
                elif invalid != 'absent':
                    replacement.write_bytes(b'not PE' if invalid == 'invalid-pe' else self.pe(0x8664 if invalid == 'wrong-arch' else 0x14c))
                prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
                previous = runners / 'deleted/files/lib/wine/i386-windows/winhlp32.exe'
                if invalid == 'unknown-layout': previous = runners / 'deleted/unknown/i386-windows/winhlp32.exe'
                link = windows / ('different.exe' if invalid == 'wrong-name' else 'winhlp32.exe')
                link.symlink_to(previous)
                with self.assertRaisesRegex(ValueError, 'broken runner file link'):
                    isolation.isolate(prefix, runners, selected)
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.readlink(), previous)
                self.assertFalse(list(windows.glob('.umu-detach-*')))

    def test_preflight_failure_leaves_all_prefix_links_and_hardlinks_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; runners.mkdir()
            original = runners / 'private.dll'; original.write_bytes(b'unchanged')
            prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
            valid = windows / 'valid.dll'; valid.symlink_to(original)
            shared = windows / 'shared.dll'; shared.hardlink_to(original)
            inode = shared.stat().st_ino
            broken = windows / 'winhlp32.exe'; broken.symlink_to(runners / 'missing/files/lib/wine/i386-windows/winhlp32.exe')
            with self.assertRaisesRegex(ValueError, 'broken runner file link'):
                isolation.isolate(prefix, runners)
            self.assertTrue(valid.is_symlink())
            self.assertTrue(broken.is_symlink())
            self.assertEqual(shared.stat().st_ino, inode)
            self.assertEqual(original.read_bytes(), b'unchanged')
            self.assertFalse(list(windows.glob('.umu-detach-*')))

    def test_existing_runner_cannot_override_selected_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'
            selected = runners / 'current'; selected.mkdir(parents=True)
            previous = runners / 'old/files/lib/wine/i386-windows/winhlp32.exe'
            previous.parent.mkdir(parents=True); previous.write_bytes(b'old valid contents')
            candidate = selected / 'files/lib/wine/i386-windows/winhlp32.exe'
            candidate.parent.mkdir(parents=True); candidate.write_bytes(self.pe(0x14c))
            prefix = root / 'Game.wine'; windows = prefix / 'drive_c/windows'; windows.mkdir(parents=True)
            link = windows / 'winhlp32.exe'; link.symlink_to(previous)
            isolation.isolate(prefix, runners, selected)
            self.assertEqual(link.read_bytes(), self.pe(0x14c))
            self.assertFalse(link.samefile(candidate))
            self.assertEqual(previous.read_bytes(), b'old valid contents')

    def test_selected_runner_outside_managed_root_or_alias_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); runners = root / 'runners'; runners.mkdir()
            external = root / 'external'; external.mkdir()
            alias = runners / 'alias'; alias.symlink_to(external, target_is_directory=True)
            prefix = root / 'Game.wine'; prefix.mkdir()
            for selected in (external, alias):
                with self.subTest(selected=selected), self.assertRaisesRegex(ValueError, 'selected runner'):
                    isolation.isolate(prefix, runners, selected)

    def test_managed_root_can_itself_be_a_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); physical = root / 'disk/runners'; physical.mkdir(parents=True)
            runners = root / 'custom'; runners.symlink_to(physical, target_is_directory=True)
            selected = runners / 'current'; selected.mkdir()
            prefix = root / 'Game.wine'; prefix.mkdir()
            isolation.isolate(prefix, runners, selected)

    def test_maintenance_detaches_before_wine_and_waits_before_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            custom = root / 'custom'; custom.mkdir()
            current = custom / 'current-UMU'
            old = custom / 'old-UMU'
            for runner in (current, old):
                (runner / 'umu-batocera').mkdir(parents=True)
                (runner / 'proton').write_bytes(b'good')
                (runner / 'umu-batocera/integrity.sha256').write_text(
                    f'{hashlib.sha256(b"good").hexdigest()}  proton\n')
            original = old / 'kernel32.dll'; original.write_bytes(b'original')
            prefix = root / 'prefix'
            windows = prefix / 'drive_c/windows/system32'; windows.mkdir(parents=True)
            (prefix / 'system.reg').touch(); (prefix / 'user.reg').touch()
            linked = windows / 'kernel32.dll'; linked.symlink_to(original)
            helper = current / 'umu-batocera/prefix-isolation.py'
            helper.write_text((ROOT / 'toolbox/overlay/umu-batocera/prefix-isolation.py').read_text())
            binaries = current / 'files/bin'; binaries.mkdir(parents=True)
            wine = binaries / 'wine'
            wine.write_text('#!/bin/bash\necho wine >>"$TRACE"\nprintf changed >"$WINEPREFIX/drive_c/windows/system32/kernel32.dll"\n')
            wine.chmod(0o755)
            server = binaries / 'wineserver'
            server.write_text('#!/bin/bash\necho "wait:$*" >>"$TRACE"\n')
            server.chmod(0o755)
            script = (ROOT / 'toolbox/overlay/bin/wine').read_text()
            protection = script[script.index('UMU_PROTECTED_MOUNTS=()'):script.index('unprotect_umu_runners()')]
            protection = protection.replace('/userdata/system/wine/custom', str(custom))
            prefix_check = script[script.index('is_prefix_root()'):script.index('find_embedded_prefix()')]
            fallback = script[script.index('if [ -z "$exe" ]; then'):script.index('args=("$@")')]
            trace = root / 'trace'
            setup = f'''set -u
export TRACE="{trace}" WINEPREFIX="{prefix}"
RUNNER_DIR="{current}"; REAL_WINE="{wine}"; ORIGINAL_WINEPREFIX="$WINEPREFIX"; LOG=/dev/null; exe=""
log() {{ :; }}
mountpoint() {{ return 1; }}
findmnt() {{ return 0; }}
mount() {{ echo protect >>"$TRACE"; }}
unprotect_umu_runners() {{ echo cleanup >>"$TRACE"; }}
'''
            result = subprocess.run(['bash', '-c', setup + protection + prefix_check + fallback,
                                     '_', 'wineboot.exe'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(original.read_bytes(), b'original')
            self.assertEqual(linked.read_bytes(), b'changed')
            events = trace.read_text().splitlines()
            self.assertEqual(events[-3:], ['wine', 'wait:-w', 'cleanup'])
            self.assertIn('protect', events[:-3])

    def test_runner_links_and_hardlinks_become_private_save_links_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runners = root / 'runners'; runners.mkdir()
            original = runners / 'kernel32.dll'; original.write_bytes(b'original')
            prefix = root / 'prefix'
            windows = prefix / 'drive_c/windows/system32'; windows.mkdir(parents=True)
            linked = windows / 'kernel32.dll'; linked.symlink_to(original)
            shared = windows / 'shared.dll'; shared.hardlink_to(original)
            saves = root / 'saves'; saves.mkdir()
            save_link = prefix / 'drive_c/save'; save_link.symlink_to(saves)
            isolation.isolate(prefix, runners)
            self.assertFalse(linked.is_symlink())
            linked.write_bytes(b'new'); shared.write_bytes(b'new')
            self.assertEqual(original.read_bytes(), b'original')
            self.assertTrue(save_link.is_symlink())

    def test_runner_directory_alias_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runners = root / 'runners'; runners.mkdir()
            windows = root / 'prefix/drive_c/windows'; windows.mkdir(parents=True)
            (windows / 'system32').symlink_to(runners)
            with self.assertRaises(ValueError):
                isolation.isolate(root / 'prefix', runners)

    def test_corrupt_unrelated_runner_protected_but_selected_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, valid in [('bad-UMU', False), ('good-UMU', True)]:
                runner = root / name
                (runner / 'umu-batocera').mkdir(parents=True)
                (runner / 'proton').write_bytes(b'good' if valid else b'bad')
                sha = hashlib.sha256(b'good').hexdigest()
                (runner / 'umu-batocera/integrity.sha256').write_text(f'{sha}  proton\n')
            script = (ROOT / 'toolbox/overlay/bin/wine').read_text()
            functions = script[script.index('UMU_PROTECTED_MOUNTS=()'):script.index('unprotect_umu_runners()')]
            functions = functions.replace('/userdata/system/wine/custom', str(root))
            setup = 'set -u\nlog() { echo "$*"; }; mountpoint() { return 1; }; mount() { return 0; }; findmnt() { return 0; }; LOG=/dev/null\n'
            for selected, expected in [('good-UMU', 0), ('bad-UMU', 90)]:
                result = subprocess.run(['bash', '-c', setup + f'RUNNER_DIR="{root / selected}"\n' + functions + '\nprotect_all_umu_runners_ro'], capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                if not expected:
                    self.assertIn(f'runner_protected_ro={root / "bad-UMU"}', result.stdout)

    def test_repair_verifies_all_archive_dlls_before_modifying(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runner = root / 'bad-UMU'
            (runner / 'umu-batocera').mkdir(parents=True)
            name = 'files/lib/wine/x86_64-windows/kernel32.dll'
            dll = runner / name; dll.parent.mkdir(parents=True); dll.write_bytes(b'damaged')
            manifest = runner / 'umu-batocera/integrity.sha256'
            manifest.write_text(f'{hashlib.sha256(b"original").hexdigest()}  {name}\n')
            archive = root / 'source.tar.xz'
            for content, valid in [(b'wrong', False), (b'original', True)]:
                with tarfile.open(archive, 'w:xz') as bundle:
                    entry = tarfile.TarInfo('upstream/' + name); entry.size = len(content)
                    bundle.addfile(entry, io.BytesIO(content))
                if valid:
                    repair.repair(runner, archive)
                else:
                    with self.assertRaises(ValueError):
                        repair.repair(runner, archive, apply=True)
                self.assertEqual(dll.read_bytes(), b'damaged')
                self.assertIn(hashlib.sha256(b'original').hexdigest(), manifest.read_text())


if __name__ == '__main__':
    unittest.main()
