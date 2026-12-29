"""Use the launcher's own identity selection with temporary games and adapters."""
from pathlib import Path
import os
import runpy
import subprocess
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / 'toolbox'
WINE = (TOOL / 'overlay/bin/wine').read_text()
RUNTIME = TOOL / 'overlay/umu-batocera/runtime-prefix.py'


def block(start, end):
    offset = WINE.index(start)
    return WINE[offset:WINE.index(end, offset)]


def checksum(text):
    return subprocess.check_output(['cksum'], input=text, text=True).split()[0]


class RunnerIdentity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.roms = self.root / 'roms/windows'
        self.umu = self.root / 'system/umu'
        self.compat = self.umu / 'compatdata'
        self.compat.mkdir(parents=True)
        self.exe = self.root / 'demo.exe'
        self.exe.touch()
        self.old = self.compat / ('demo-' + checksum('standalone|' + str(self.exe)))
        self.helper = self.root / 'runtime-prefix.py'
        self.helper.write_text(RUNTIME.read_text().replace('/userdata', str(self.root)))

    def launch(self, game='', runner='A-UMU', success=True):
        script = '''set -eu
log() { echo "$*" >>"$LOG"; }
GAME_DIR=game
UMU_CACHE="$COMPAT_ROOT/../cache"
ORIGINAL_PREFIX_CANON="$ORIGINAL_WINEPREFIX"
EMBEDDED_PREFIX="$ORIGINAL_PREFIX_CANON"
COMPRESSED_OVERLAY=0
MATERIALIZED_PREFIX=""
''' + block('select_runtime_identity() {', 'prepare_materialized_prefix() {') + '''
if [ -n "$ORIGINAL_WINEPREFIX" ]; then
''' + block('    wine_anchor="$(basename', '    log "wine_split_prefix=1"') + '''
    select_runtime_identity "$RUNTIME_KIND" "$RUNTIME_ANCHOR" "$RUNTIME_SAFE"
    IDENTITY_ANCHOR="$wine_anchor"
fi
''' + block('seed_standalone_prefix() {', 'MODE="standard"') + '''
printf '%s\\n' "$PREFIX" "$MATERIALIZED_PREFIX"
'''
        result = subprocess.run(['bash', '-c', script.replace('/userdata', str(self.root))],
            env=dict(os.environ, ORIGINAL_WINEPREFIX=str(self.roms / game) if game else '',
                     RUNNER_DIR=str(self.root / runner), COMPAT_ROOT=str(self.compat),
                     EXE_ABS=str(self.exe), LOG=str(self.root/'log'), RUNTIME_HELPER=str(self.helper)),
            text=True, capture_output=True)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return tuple(Path(name) for name in result.stdout.splitlines())

    def test_homonyms_are_distinct_and_root_keeps_existing_keys(self):
        root = self.launch('A game.wine')
        self.assertEqual(root[0].name, 'A_game-' + checksum('embedded|A game.wine|A-UMU'))
        self.assertEqual(root[1].name, 'A_game.wine-' + checksum(
            'wine-split-pfx|A game.wine|' + str(self.root / 'A-UMU')))
        games = [root, self.launch('foo/A game.wine'), self.launch('bar/A game.wine'),
                 self.launch('foo/A game.wine', 'B-UMU')]
        for column in zip(*games):
            self.assertEqual(len(set(column)), 4)
        self.assertEqual(games[1], self.launch('foo/A game.wine'))

    def test_only_the_recorded_game_can_resume_a_legacy_copy(self):
        store = runpy.run_path(str(self.helper))['PrefixStore']()
        old = self.launch('A game.wine')[1]
        old.mkdir()
        store.write(old, dict(version=1, prefix=str(old), phase='recovery', runner='A-UMU',
                              game_dir='game', source=str(self.roms/'foo/A game.wine')))
        self.assertEqual(self.launch('foo/A game.wine')[1], old)
        self.assertNotEqual(self.launch('bar/A game.wine')[1], old)
        self.assertNotEqual(self.launch('foo/A game.wine', 'B-UMU')[1], old)
        alternate = self.launch('A game.wine')[1]
        self.assertNotEqual(alternate, old)
        self.assertTrue(old.is_dir())
        alternate.mkdir()
        old.rmdir()
        self.assertEqual(self.launch('A game.wine')[1], alternate)

    def test_resolver_recognizes_relative_gamelist_paths(self):
        for path in (TOOL/'umu-gameid-resolver.py', TOOL/'overlay/umu-batocera/umu-gameid-resolver.py'):
            api = runpy.run_path(str(path))
            games = [dict(path=n + '/A game.wine', title=n) for n in ('foo', 'bar')]
            game, match = api['find_batocera_game']('/userdata/roms/windows/bar/A game.wine', games)
            self.assertEqual((game['title'], match), ('bar', 'PATH_EXACT'))

    def test_compressed_identity_requires_matching_backing_filename(self):
        source = self.root / 'sys/loop14/loop/backing_file'
        source.parent.mkdir(parents=True)
        code = block('    archive_device="$(findmnt', '    # Materialize the merged Wine prefix')
        script = '''set -eu
findmnt() { echo /dev/loop14; }
OVERLAY_LOWERDIR=/merged
compressed_anchor="A game.wsquashfs"
GAME_PATH_ID="$compressed_anchor"
''' + code.replace('/sys/class/block', str(self.root / 'sys')) + 'echo "$GAME_PATH_ID"'
        for path, expected in ((r'folder/A\040game.wsquashfs', 'folder/A game.wsquashfs'),
                               ('folder/other.wsquashfs', 'A game.wsquashfs')):
            source.write_text('/userdata/roms/windows/' + path + '\n')
            self.assertEqual(subprocess.check_output(['bash', '-c', script], text=True).strip(), expected)

    def test_manual_game_detection_respects_explicit_prefix_and_system_directories(self):
        script = 'set -eu\nlog() { :; }\n' + block('is_prefix_root() {', '# Find the executable') + (
            block('# Discover a manually launched game', '# Lock before creating adapters')
            + 'printf "%s" "$ORIGINAL_WINEPREFIX"')
        wine = self.root / 'A game.wine'
        wine.mkdir()
        for name in ('system.reg', 'user.reg'):
            (wine / name).touch()
        for directory, prefix, expected in [('game', '', str(wine)), ('users', '', ''),
                                            ('windows', '', ''), ('game', 'chosen', 'chosen')]:
            exe = wine / 'drive_c' / directory / 'demo.exe'
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.touch()
            result = subprocess.check_output(['bash', '-c', script], text=True,
                env=dict(os.environ, EXE_ABS=str(exe), ORIGINAL_WINEPREFIX=prefix))
            self.assertEqual(result, expected)

    def test_standalone_import_preserves_legacy_saves_and_rebases_drive(self):
        save = Path('drive_c/users/user/saves/game.dat')
        (self.old / save.parent).mkdir(parents=True)
        (self.old / save).write_text('legacy')
        (self.old / '.umu-standard-prefix').touch()
        (self.old / 'pfx').symlink_to(self.old)
        (self.old / 'c:').symlink_to(self.old / 'drive_c')
        (self.old / 'external').symlink_to(self.root / 'saves')
        a = self.launch()[0]
        b = self.launch(runner='B-UMU')[0]
        self.assertEqual(len({a, b, self.old}), 3)
        self.assertTrue((a / 'pfx').samefile(a))
        self.assertTrue((a / 'c:').samefile(a / 'drive_c'))
        self.assertEqual((a / 'external').readlink(), self.root / 'saves')
        (a / save).write_text('updated')
        self.assertEqual((self.launch()[0] / save).read_text(), 'updated')
        for root in (self.old, b):
            self.assertEqual((root / save).read_text(), 'legacy')

    def test_standalone_refuses_unmarked_or_redirected_legacy_prefix(self):
        self.old.mkdir()
        self.launch(success=False)
        (self.old / '.umu-standard-prefix').touch()
        (self.old / 'pfx').symlink_to(self.root)
        self.launch(success=False)
        self.assertEqual(list(self.compat.iterdir()), [self.old])

    def test_second_launch_cannot_detach_an_active_overlay(self):
        import fcntl
        code = block('MATERIALIZED_LOCKED=0', 'copy_materialized_prefix() {')
        launch = block('            # A second launch', '            ALIAS_BOUND=1')
        script = '''set -eu
log() { echo "$*"; }
mountpoint() { return 0; }
umount() { echo "unexpected unmount"; }
mount() { echo "unexpected mount"; }
LOG=/dev/null
ORIGINAL_WINEPREFIX="/run/wine/A.wsquashfs"
ORIGINAL_PREFIX_CANON="$ORIGINAL_WINEPREFIX"
''' + code + launch
        with (self.umu / '.materialized-prefix.lock').open('w') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            result = subprocess.run(['bash', '-c', script.replace('/userdata', str(self.root))],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 82, result.stderr)
        self.assertIn('another materialized-prefix session is active', result.stdout)
        self.assertNotIn('unexpected', result.stdout)
        self.assertFalse((self.umu / 'merged-prefixes').exists())
