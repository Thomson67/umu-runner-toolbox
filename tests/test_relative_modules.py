"""Runner links must survive relocation between Batocera, the copy and Proton."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

OVERLAY = Path(__file__).resolve().parents[1] / 'toolbox/overlay'
MIRROR = (OVERLAY / 'bin/wine').read_text().split("<<'PREFIX_RETURN_SYNC'\n", 1)[1].split(
    '\nPREFIX_RETURN_SYNC\n', 1)[0]
WIN = Path('drive_c/windows')
DLL = WIN / 'system32/user32.dll'


class RelativeModuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.custom = self.root / 'userdata/system/wine/custom'
        self.first = self.custom / 'A-UMU'
        self.second = self.custom / 'B-UMU'
        self.src = self.root / 'userdata/roms/windows/Test game.wine'
        self.runtime = self.root / 'userdata/system/umu/materialized-prefixes/test'
        self.pe = Path('files/lib64/wine/x86_64-windows')
        for runner in (self.first, self.second):
            folder = runner / 'umu-batocera'
            folder.mkdir(parents=True)
            for script in ('prefix-copy.py', 'prefix-isolation.py'):
                shutil.copyfile(OVERLAY / 'umu-batocera' / script, folder / script)
            (runner / self.pe).mkdir(parents=True)
            for name in ('user32.dll', 'ntdll.dll', 'kernel32.dll'):
                (runner / self.pe / name).write_bytes(
                    b'MZ' + bytes(58) + (64).to_bytes(4, 'little') + b'PE\x00\x00\x64\x86' + runner.name.encode())
        self.copy = runpy.run_path(str(self.second / 'umu-batocera/prefix-copy.py'))['copy_prefix']
        self.isolate = runpy.run_path(str(self.second / 'umu-batocera/prefix-isolation.py'))['isolate']
        (self.src / DLL.parent).mkdir(parents=True)
        (self.src / 'drive_c/game').mkdir()
        (self.src / 'system.reg').write_text('registry')
        self.original = self.first / self.pe / DLL.name

    def prepare(self, original=None):
        (self.runtime / 'drive_c').mkdir(parents=True)
        self.copy(self.src, self.runtime, 'game', '', [], lambda _: None, canonical_source=original)

    def sync(self, original='', adapter=''):
        subprocess.run([sys.executable, '-IB', '-', self.runtime, self.src, 'game', '', '[]',
                        self.second, original, adapter], input=MIRROR, text=True, check=True)

    def test_round_trip_and_switch_back(self):
        link = self.src / DLL
        value = os.path.relpath(self.original, link.parent)
        link.symlink_to(value)
        for runner in (self.second, self.first):
            self.prepare()
            self.assertTrue((self.runtime / DLL).samefile(self.original))
            self.isolate(self.runtime, self.custom, runner, materialized=True)
            private = self.runtime / DLL
            module = runner / self.pe / DLL.name
            self.assertEqual(private.read_bytes(), module.read_bytes())
            self.assertFalse(private.samefile(module))
            if runner == self.first:
                # Model a Proton rewrite to an equivalent absolute link.
                private.unlink()
                private.symlink_to(self.original)
            self.sync()
            self.assertEqual(os.readlink(link), value)
            shutil.rmtree(self.runtime)

    def test_overlay_alias_uses_original_mount_depth(self):
        original = self.root / 'run/wine/Test game.wsquashfs'
        alias = self.root / 'userdata/system/umu/merged-prefixes/test'
        alias.parent.mkdir(parents=True)
        self.src.rename(alias)
        self.src = alias
        value = os.path.relpath(self.original, (original / DLL).parent)
        (alias / DLL).symlink_to(value)
        self.prepare(original)
        self.assertTrue((self.runtime / DLL).samefile(self.original))
        self.sync(original)
        self.assertEqual(os.readlink(alias / DLL), value)

    def test_link_created_in_private_prefix_or_adapter(self):
        self.prepare()
        alias = self.root / 'userdata/system/umu/compatdata/game/pfx'
        alias.parent.mkdir(parents=True)
        alias.symlink_to(self.runtime)
        for view in (self.runtime, alias):
            with self.subTest(view=view):
                private = self.runtime / DLL
                private.unlink(missing_ok=True)
                private.symlink_to(os.path.relpath(self.original, (view / DLL).parent))
                (self.src / DLL).unlink(missing_ok=True)
                self.sync(self.src, alias)
                self.assertTrue((self.src / DLL).samefile(self.original))

    def test_external_links_saves_and_local_files_unchanged(self):
        ext = self.root / 'shared'
        ext.mkdir()
        (ext / 'user32.dll').write_bytes(b'external')
        links = {DLL: ext / DLL.name, WIN / 'other': ext,
                 Path('drive_c/users/user/save'): ext,
                 WIN / 'system32/renamed.dll': self.original}
        raw = {}
        for rel, target in links.items():
            dest = self.src / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            raw[rel] = os.path.relpath(target, dest.parent)
            dest.symlink_to(raw[rel])
        local = WIN / 'system32/local.dll'
        (self.src / local).write_bytes(b'local')
        self.prepare()
        self.sync()
        for folder in (self.src, self.runtime):
            for rel, value in raw.items():
                self.assertEqual(os.readlink(folder / rel), value)
            self.assertEqual((folder / local).read_bytes(), b'local')
        self.assertEqual((ext / DLL.name).read_bytes(), b'external')

    def test_declared_relative_alias_and_unmounted_original(self):
        original = self.root / 'run/wine/Game.wsquashfs'
        alias = self.root / 'userdata/system/umu/merged-prefixes/test'
        alias.parent.mkdir(parents=True)
        self.src.rename(alias)
        self.src = alias
        rel = DLL.with_name('provider.dll')
        raw = os.path.relpath(self.original, (original / rel).parent)
        (alias / rel).symlink_to(raw)
        for runner, name in ((self.first, DLL.name), (self.second, 'kernel32.dll')):
            template = runner / 'files/share/default_pfx' / rel
            template.parent.mkdir(parents=True)
            template.symlink_to(runner / self.pe / name)
        self.prepare(original)
        self.isolate(self.runtime, self.custom, self.second, materialized=True)
        private = self.runtime / rel
        self.assertFalse(private.is_symlink())
        self.assertEqual(private.read_bytes(), (self.second / self.pe / 'kernel32.dll').read_bytes())
        self.sync(original)
        self.assertEqual(os.readlink(alias / rel), raw)

    def test_alternate_font_and_matching_debug_symbols_survive_a_round_trip(self):
        font = WIN / 'Fonts/arial.ttf'
        symbols = DLL.with_suffix('.dll.debug')
        for runner in (self.first, self.second):
            folder = runner / 'files/share/wine/fonts'
            (folder/'alt').mkdir(parents=True)
            (folder / 'arial.ttf').write_bytes(b'OTTOdefault')
            (folder / 'alt/arial.ttf').write_bytes(b'OTTO' + runner.name.encode())
        (self.src / font.parent).mkdir()
        old_font = self.first / 'files/share/wine/fonts/alt/arial.ttf'
        old_symbols = self.original.with_suffix('.dll.debug')
        old_symbols.write_bytes(b'only valid for the first runner')
        for rel, target in ((DLL, self.original), (font, old_font), (symbols, old_symbols)):
            path = self.src / rel
            path.symlink_to(os.path.relpath(target, path.parent))
        self.prepare()
        self.isolate(self.runtime, self.custom, self.second, materialized=True)
        self.assertEqual((self.runtime / font).read_bytes(), b'OTTO' + self.second.name.encode())
        self.assertFalse(os.path.lexists(self.runtime / symbols))
        self.assertEqual((self.runtime / DLL).read_bytes(), (self.second / self.pe / DLL.name).read_bytes())
        self.sync()
        self.assertTrue((self.src / symbols).samefile(old_symbols))
        self.assertTrue((self.src / font).samefile(old_font))

    def test_optional_symbols_do_not_make_other_files_optional(self):
        bad = self.src / DLL.with_name('required.debug')
        bad.symlink_to(self.first / self.pe / 'required.debug')
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'required.debug'):
            self.isolate(self.runtime, self.custom, self.second, materialized=True)
        self.assertTrue(bad.is_symlink())
