"""Regression cases for user-defined caches and the optional launch display."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / 'toolbox/overlay'
WRAPPER = (OVERLAY / 'bin/wine').read_text()
SYNC = WRAPPER.split("<<'PREFIX_RETURN_SYNC'\n", 1)[1].split('\nPREFIX_RETURN_SYNC\n', 1)[0]


def module(name):
    spec = importlib.util.spec_from_file_location(name, OVERLAY / 'umu-batocera' / (name + '.py'))
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


cache = module('prefix-copy')
splash = module('umu-splash')


class CacheTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.src = self.root / 'Game.wine'
        self.dst = self.root / 'copy'
        self.cfg = self.src / 'autorun.cmd'
        self.rel = Path('drive_c/users/steamuser/AppData/Local/Un jeu/Shader Cache')
        self.temp = self.rel.parents[1] / 'Temp'
        for path in (self.src / self.rel, self.src / self.temp,
                     self.src / 'drive_c/game', self.dst / 'drive_c'):
            path.mkdir(parents=True)
        self.cfg.write_text(f'CACHEDIR={self.rel}\n')
        (self.src / self.rel / 'old.bin').write_bytes(b'x' * 32768)
        (self.src / self.rel.parent / 'save').write_text('keep')
        (self.src / 'drive_c/game/game.exe').write_text('payload')
        (self.src / 'user.reg').write_text('registry')
        self.log = io.StringIO()
        redirect = redirect_stderr(self.log)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def copy(self):
        self.plan = cache.discover(self.src, 'game')
        values = []
        cache.copy_prefix(self.src, self.dst, 'game', '', self.plan, values.append)
        self.assertEqual(values[0], 0)
        self.assertEqual(values[-1], 100)
        self.assertEqual(sorted(values), values)

    def persist(self):
        return subprocess.run([sys.executable, '-I', '-', self.dst, self.src, 'game', '',
                               json.dumps(list(map(str, self.plan)))], input=SYNC, text=True,
                              capture_output=True, timeout=5)

    def test_roundtrip_keeps_caches_and_sibling_saves(self):
        self.copy()
        self.assertIn('runtime_space_cache_excluded_kib=' + str(cache.size_kib([self.src / self.rel])),
                      self.log.getvalue())
        self.assertEqual(list((self.dst / self.rel).iterdir()), [])
        self.assertFalse((self.dst / 'drive_c/game').exists())
        old = self.src / self.rel / 'old.bin'
        inode = old.stat().st_ino
        (self.src / self.rel / 'new.bin').write_text('from game')
        (self.dst / self.rel.parent / 'save').write_text('updated')
        self.cfg.write_text('CACHEDIR=\n')  # edits during play apply on next launch
        result = self.persist()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(old.stat().st_ino, inode)
        self.assertEqual((self.src / self.rel / 'new.bin').read_text(), 'from game')
        self.assertEqual((self.src / self.rel.parent / 'save').read_text(), 'updated')
        self.assertEqual(self.cfg.read_text(), 'CACHEDIR=\n')

    def test_no_directive_keeps_full_copy_and_return(self):
        self.cfg.unlink()
        self.copy()
        self.assertFalse(self.plan)
        (self.dst / self.rel / 'old.bin').write_bytes(b'changed')
        self.assertEqual(self.persist().returncode, 0)
        self.assertEqual((self.src / self.rel / 'old.bin').read_bytes(), b'changed')

    def test_multiline_crlf_and_dedup(self):
        self.cfg.write_bytes(f'\ufeffCACHEDIR={self.rel};{self.temp}\r\ncachedir={self.rel},{self.temp}'.encode())
        self.assertEqual(cache.discover(self.src, 'game'), sorted([self.rel, self.temp]))

    def test_sensitive_paths_and_traversal_are_rejected(self):
        for item in ('drive_c', 'drive_c/windows/cache', 'drive_c/game/Cache',
                     '/drive_c/users/u/AppData/Local/Cache', 'drive_c/users/u/AppData/Local',
                     'users/u/AppData/Local/../Cache', 'users/u/AppData/Local/Saves/Cache',
                     'drive_c/users/u/AppData/Local/App/*Cache', 'C:\\Data', 'drive_c/ProgramData/cache',
                     'users/u/AppData/Local/Game/Settings'):
            with self.subTest(item=item), self.assertRaises(ValueError):
                cache.cache_name(item)

    def test_skip_missing_and_mount_conflicts(self):
        self.cfg.write_text(f'CACHEDIR={self.rel}/missing/Cache')
        self.assertEqual(cache.discover(self.src, 'game'), [])
        self.cfg.write_text(f'CACHEDIR={self.rel}')
        for mount in [self.rel.parent, self.rel, self.rel / 'mounted']:
            with patch.object(cache, 'mounted_below', return_value={mount}):
                self.assertEqual(cache.discover(self.src, 'game'), [])

    def test_nested_or_savedir_overlap_falls_back(self):
        nested = self.rel / 'Temp'
        (self.src / nested).mkdir()
        for other in (f'CACHEDIR={nested}', f'SAVEDIR={self.rel.parent}',
                      f'SAVEDIR={nested}', f'SAVEDIR="{str(self.rel).upper()}"'):
            self.cfg.write_text(f'CACHEDIR={self.rel}\n{other}')
            self.assertEqual(cache.discover(self.src, 'game'), [])
        self.cfg.write_text(f'CACHEDIR={self.rel}\nSAVEDIR=drive_c/game/My Saves')
        self.assertEqual(cache.discover(self.src, 'game'), [self.rel])
        self.assertFalse(cache.discover(self.src, 'game', artitux=True, compressed=True))

    def test_link_to_external_cache_and_changed_parent_refused(self):
        original = self.src / self.rel.parent
        outside = self.root / 'external'
        original.rename(outside)
        original.symlink_to(outside)
        self.assertEqual(cache.discover(self.src, 'game'), [])
        with self.assertRaises(OSError), cache.directory_fd(self.src / self.rel):
            self.fail('redirected component opened')

    def test_changed_parent_stops_return_before_registry_write(self):
        self.copy()
        (self.dst / 'user.reg').write_text('changed')
        (self.dst / self.rel.parent).rename(self.root / 'lost')
        self.assertNotEqual(self.persist().returncode, 0)
        self.assertEqual((self.src / 'user.reg').read_text(), 'registry')
        self.assertTrue((self.src / self.rel / 'old.bin').exists())

    def test_unexpected_files_in_empty_placeholder_refuse_sync(self):
        self.copy()
        file = self.dst / self.rel / 'unexpected'
        file.write_text('unique')
        self.assertNotEqual(self.persist().returncode, 0)
        self.assertEqual(file.read_text(), 'unique')
        self.assertTrue((self.src / self.rel / 'old.bin').exists())

    def test_no_recursive_cache_deletion_on_redirected_return(self):
        self.copy()
        original = self.src / self.rel
        original.rename(self.root / 'old')
        original.symlink_to(self.root / 'old')
        self.assertNotEqual(self.persist().returncode, 0)
        self.assertEqual((original / 'old.bin').stat().st_size, 32768)

    def test_failed_copy_does_not_report_completion(self):
        values = []
        with patch.object(cache.subprocess, 'Popen', side_effect=OSError('no cp')), \
                patch.object(cache, 'size_kib', return_value=1234):
            with self.assertRaises(OSError):
                cache.copy_prefix(self.src, self.dst, 'game', '', [self.rel], values.append)
        self.assertNotIn(100, values)

    def test_no_namespace_support_falls_back_before_copy(self):
        api = module('runtime-prefix')
        store = api.PrefixStore(self.root / 'umu')
        rt = store.root / 'prefix'
        pid = os.getpid()
        with patch.object(api, 'mounted', return_value=False), \
                patch.object(cache, 'private_namespace', side_effect=OSError('unavailable')), \
                patch.object(cache, 'TOOLBOX', self.root), \
                patch.object(cache.runpy, 'run_path', return_value={'PrefixStore': lambda: store,
                                                                   'process_token': api.process_token}):
            (self.root / 'config').mkdir()
            (self.root / 'config/splash-mode').write_text('off')
            store.begin(rt, self.src, pid, game_dir='game')
            (rt / 'drive_c').mkdir()
            cache.prepare(self.src, rt, pid, '', '0', '0')
            self.assertEqual(store.read(rt)['cache_dirs'], [])
            self.assertTrue((rt / self.rel / 'old.bin').is_file())
            store.phase(rt, pid, 'running')
            with patch.object(cache, 'private_namespace', return_value=None):
                with self.assertRaisesRegex(ValueError, 'changed during recovery'):
                    cache.prepare(self.src, rt, pid, '', '0', '1')


class SplashTests(unittest.TestCase):
    def test_auto_closes_before_import_on_fast_copy(self):
        result = subprocess.run([sys.executable, '-I', '-S', splash.__file__, 'auto'],
                                input=bytes([0, 25, 100]), capture_output=True, timeout=2)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_mode_off_starts_no_display(self):
        with tempfile.TemporaryDirectory() as work, patch.object(cache, 'TOOLBOX', Path(work)):
            (Path(work) / 'config').mkdir()
            (Path(work) / 'config/splash-mode').write_text('off')
            with patch.object(cache.subprocess, 'Popen') as start, cache.progress() as send:
                send(100)
                start.assert_not_called()

    def test_graphics_failure_is_nonfatal(self):
        with patch.object(cache.subprocess, 'Popen', side_effect=OSError('no display')), \
                cache.progress() as send:
            send(100)

    def test_custom_logo_import_is_atomic(self):
        with tempfile.TemporaryDirectory() as work, patch.object(splash, 'CONFIG', Path(work)):
            dst = Path(work) / 'splash-logo.png'
            with patch.object(splash, 'png', return_value=(b'new', None)):
                splash.import_logo('custom')
            with patch.object(splash, 'png', side_effect=ValueError('bad PNG')), self.assertRaises(ValueError):
                splash.import_logo('bad')
            self.assertEqual(dst.read_bytes(), b'new')

    def test_stable_release_supersedes_test_build(self):
        manager = (ROOT / 'toolbox/umu-toolbox.sh').read_text()
        block = manager[manager.index('version_is_newer() {'):manager.index('startup_update_check() {')]
        for old, new, code in [('0.14.0-test1','0.14.0-test2',0),
                               ('0.14.0-test2','0.14.0',0), ('0.14.0-test2','0.13.22',1),
                               ('0.14.0','0.14.0-test1',1), ('0.13.22','0.14.0',0)]:
            proc = subprocess.run(['bash','-c',block + 'version_is_newer "$1" "$2"', '_', old, new])
            self.assertEqual(proc.returncode, code)

    def test_settings_menu_writes_only_selected_settings(self):
        manager = (ROOT / 'toolbox/umu-toolbox.sh').read_text()
        block = manager[manager.index('save_splash_setting() {'):manager.index('settings_menu() {')]
        with tempfile.TemporaryDirectory() as tmp:
            for language in ('fr', 'en'):
                script = '''set -eu
                ROOT="$1"; OVERLAY="$1/overlay"; RUNNER_LOG_DIR="$1"
                declare -A I18N
                source "$2"
                i18n() { local fmt="${I18N[$1]}"; shift; printf "$fmt" "$@"; }
                menu_choice() { head -1 "$ROOT/choices"; sed -i 1d "$ROOT/choices"; }
                printf 'always\\nlauncher\\n0\\n' >"$ROOT/choices"
                ''' + block + '\nsplash_menu\n'
                subprocess.run(['bash','-c',script,'_',tmp,ROOT / f'toolbox/lang/{language}.sh'],
                               check=True, timeout=4)
                self.assertEqual((Path(tmp) / 'config/splash-mode').read_text(), 'always\n')
                self.assertEqual((Path(tmp) / 'config/splash-logo').read_text(), 'launcher\n')


if __name__ == '__main__':
    unittest.main()
