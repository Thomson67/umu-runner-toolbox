"""Write-through SAVEDIR contract, lock policy and interruption safety."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

OVERLAY = Path(__file__).resolve().parents[1] / 'toolbox/overlay'
spec = importlib.util.spec_from_file_location('save', OVERLAY / 'umu-batocera/direct-save.py')
save = importlib.util.module_from_spec(spec)
spec.loader.exec_module(save)
SYNC = (OVERLAY / 'bin/wine').read_text().split("<<'PREFIX_RETURN_SYNC'\n", 1)[1].split(
    '\nPREFIX_RETURN_SYNC\n', 1)[0]


class SaveBindTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src = self.root / 'Game.wine'
        self.runtime = self.root / 'runtime'
        self.rel = Path('drive_c/users/steamuser/AppData/Local/AmericasLauncher/shared-saves')
        self.entry = self.src / self.rel
        self.hub = self.root / 'windows' / 'Shared Saves'
        self.cfg = self.src / 'autorun.cmd'
        self.game = self.src / 'drive_c/game'
        for path in (self.entry.parent, self.hub, self.game, self.runtime / 'drive_c'):
            path.mkdir(parents=True)
        self.entry.symlink_to(self.hub)
        self.cfg.write_text(f'\ufeffSAVEDIR="{self.rel}/"\r\n')
        (self.hub / 'slot1').write_text('primary')
        (self.src / 'user.reg').write_text('original')
        self.enterContext(patch.object(save, 'SAVES', self.hub.parent))

    def test_scope_and_case(self):
        self.assertEqual(save.savedir(self.src, 'game'), (self.rel, False))
        for path in ('drive_c/users/Player 2/Documents/Un jeu', 'drive_c/users/u/Saved Games/X',
                     'drive_c/users/u/AppData/Roaming/Game', 'drive_c/ProgramData/Vendor/Saves',
                     'drive_c/game/Save Files'):
            self.cfg.write_text('SAVEDIR=' + path.replace('/', '\\'))
            self.assertEqual(save.savedir(self.src, 'game'), (Path(path), '/game/' in path))

    def test_unsafe_or_ambiguous_path(self):
        for path in ('', '/etc', 'drive_c/windows/win', 'drive_c/game', 'drive_c/game/../x',
                     'drive_c/game/saves;drive_c/game/other', 'drive_c/game/x\nSAVEDIR=drive_c/game/y',
                     'drive_c/users/u/Documents', 'drive_c/users/u/AppData/Local',
                     'drive_c/other/saves', 'drive_c/game/.umu-lock', 'drive_c/game/x*'):
            self.cfg.write_text('SAVEDIR=' + path)
            with self.subTest(path=path), self.assertRaises(ValueError):
                save.savedir(self.src, 'game')

    def test_redirected_parent_missing_link_or_legacy_recovery(self):
        self.entry.parent.rename(self.root / 'redirected')
        self.entry.parent.symlink_to(self.root / 'redirected')
        with self.assertRaisesRegex(ValueError, 'parent'):
            save.describe(self.src, 'game')
        self.entry.parent.unlink()
        (self.root / 'redirected').rename(self.entry.parent)
        self.entry.unlink()
        with self.assertRaises(FileNotFoundError):
            save.describe(self.src, 'game')
        self.entry.symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, 'outside'):
            save.describe(self.src, 'game')
        Path(str(self.entry) + '.umu-direct-link').symlink_to(self.hub)
        with self.assertRaisesRegex(ValueError, 'legacy'):
            save.describe(self.src, 'game')
        self.assertEqual((self.hub / 'slot1').read_text(), 'primary')

    def test_nfs_and_local_mount_policy(self):
        for fs in ('nfs', 'nfs4'):
            save.check_fs(fs, {'rw', 'local_lock=none'})
            for option in ('nolock', 'local_lock=all', 'local_lock=flock', 'ro'):
                with self.subTest(fs=fs, option=option), self.assertRaises(ValueError):
                    save.check_fs(fs, {option})
        save.check_fs('ext4', {'rw'})
        for fs in ('cifs', 'fuse.sshfs', 'unknown'):
            with self.assertRaises(ValueError):
                save.check_fs(fs, {'rw'})

    def test_exclusive_per_destination_stable_inode_and_release(self):
        other = self.root / 'other'
        other.mkdir()
        with save.directory_fd(self.hub) as directory, save.directory_fd(other) as independent:
            with (self.hub / save.LOCK).open('a+') as one, (other / save.LOCK).open('a+') as two:
                save.check_lock(one.fileno(), directory)
                save.check_lock(two.fileno(), independent)
                with (self.hub / save.LOCK).open('r+') as competitor:
                    with self.assertRaisesRegex(ValueError, 'busy'):
                        save.check_lock(competitor.fileno(), directory)
                inode = os.fstat(one.fileno()).st_ino
            with (self.hub / save.LOCK).open('r+') as retry:
                self.assertEqual(os.fstat(retry.fileno()).st_ino, inode)
                save.check_lock(retry.fileno(), directory)

    def test_lock_replacement_and_hardlinks_rejected(self):
        lock = self.hub / save.LOCK
        with save.directory_fd(self.hub) as directory, lock.open('w+') as handle:
            os.link(lock, self.root / 'hardlink')
            with self.assertRaises(ValueError):
                save.check_lock(handle.fileno(), directory)
            lock.unlink()
            lock.symlink_to(self.root / 'hardlink')
            with self.assertRaises(ValueError):
                save.check_lock(handle.fileno(), directory)

    def test_interrupted_game_mountpoint_and_conflicting_data(self):
        entry = self.game / 'Save Game'
        entry.symlink_to(self.hub)
        self.cfg.write_text('SAVEDIR=drive_c/game/Save Game')
        plan = save.describe(self.src, 'game')
        save.game_link(self.src, plan)
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            save.copy['discover'](self.src, 'game')
        # Interrupted after moving the link but before creating the directory.
        entry.rmdir()
        self.assertEqual(save.describe(self.src, 'game'), plan)
        save.game_link(self.src, plan)
        (entry / 'unexpected').write_text('keep')
        with self.assertRaises(ValueError):
            save.game_link(self.src, plan, restore=True)
        self.assertEqual((entry / 'unexpected').read_text(), 'keep')
        (entry / 'unexpected').unlink()
        save.game_link(self.src, plan, restore=True)
        self.assertTrue(entry.is_symlink())
        self.assertEqual(entry.resolve(), self.hub)

    def test_copy_and_return_never_mirror_save_data(self):
        plan = save.describe(self.src, 'game')
        save.copy['copy_prefix'](self.src, self.runtime, 'game', '', [], lambda n: None, plan)
        placeholder = self.runtime / self.rel
        self.assertFalse(placeholder.is_symlink())
        self.assertEqual(list(placeholder.iterdir()), [])
        (self.runtime / 'user.reg').write_text('updated')
        def persist():
            return subprocess.run([sys.executable, '-I', '-', self.runtime, self.src, 'game', '',
                                   json.dumps(dict(save=plan, caches=[]))],
                                  input=SYNC, text=True, capture_output=True)
        (placeholder / 'unexpected').write_text('new')
        self.assertNotEqual(persist().returncode, 0)
        self.assertEqual((self.src / 'user.reg').read_text(), 'original')
        (placeholder / 'unexpected').unlink()
        placeholder.parent.rename(self.root / 'moved')
        placeholder.parent.symlink_to(self.root / 'moved')
        self.assertNotEqual(persist().returncode, 0)
        placeholder.parent.unlink()
        (self.root / 'moved').rename(placeholder.parent)
        result = persist()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.entry.is_symlink())
        self.assertEqual((self.hub / 'slot1').read_text(), 'primary')
        self.assertEqual((self.src / 'user.reg').read_text(), 'updated')
