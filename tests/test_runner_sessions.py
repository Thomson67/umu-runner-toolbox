"""Reversible runner isolation in the live Wine bottle, without a return copy."""
import os
import subprocess
import sys
import unittest

if __package__:
    from . import test_runner_switch as fixtures
else:
    import test_runner_switch as fixtures


class RunnerSessionTests(unittest.TestCase):
    def setUp(self):
        self.fx = fx = fixtures.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.userdata = fx.root / 'userdata'
        self.game = self.userdata / 'roms/windows/A game.pc'
        self.game.mkdir(parents=True)
        (self.game / 'play.exe').write_bytes(b'game')
        self.prefix = fx.source.rename(fx.root / 'A game.pc.wine')
        (self.prefix / 'user.reg').write_text('before')
        self.windows = self.prefix / fixtures.WINDOWS
        self.shared = self.windows / 'system32/shared.dll'
        self.changed = self.windows / 'syswow64/shared.dll'
        self.omitted = self.windows / 'system32/winepipewire.drv'
        self.old = {p: p.readlink() for p in (self.shared, self.changed, self.omitted)}
        self.selected = fx.second / 'files/lib/wine/x86_64-windows/shared.dll'
        self.native = self.windows / 'system32/custom.dll'
        self.native.write_bytes(b'local DLL')
        self.save = self.prefix / 'drive_c/save'
        self.savedir = fx.root / 'persistent saves'
        self.savedir.mkdir()
        self.save.symlink_to(self.savedir)
        (self.savedir / 'slot').write_bytes(b'progress')
        self.cli = [sys.executable, '-I', fixtures.HELPER, self.prefix, '--runners', fx.runners]
        self.with_runner = self.cli + ['--selected-runner', fx.second]

    def assert_isolated(self):
        self.assertFalse(os.path.lexists(self.omitted))
        self.assertFalse(self.shared.is_symlink())
        self.assertFalse(self.changed.is_symlink())
        self.assertEqual(self.shared.read_bytes(), self.selected.read_bytes())
        self.assertFalse(self.shared.samefile(self.selected))

    def assert_restored(self):
        for link in (self.shared, self.omitted):
            self.assertEqual(link.readlink(), self.old[link])
        self.assertEqual(self.save.readlink(), self.savedir)
        self.assertEqual((self.save / 'slot').read_bytes(), b'progress')
        self.assertEqual(self.native.read_bytes(), b'local DLL')
        self.assertEqual(self.selected.read_bytes(), fixtures.pe(0x8664, self.fx.second.name + 'shared.dll'))
        self.assertEqual(self.old[self.changed].read_bytes(), fixtures.pe(0x14c, self.fx.first.name + 'shared.dll'))

    def wrapper(self, argument, status):
        # Execute the entire wrapper. Only Wine, UMU, hotkeys and mount operations
        # are stand-ins, all rooted in the test directory.
        fx = self.fx
        script = fixtures.WRAPPER.replace('/userdata/system/wine/custom', str(fx.runners))
        script = script.replace('/userdata', str(self.userdata))
        script = script.replace('/run/umu-batocera', str(fx.root / 'run/umu-batocera'))
        wrapper = fx.second / 'bin/wine'
        wrapper.write_text(script)
        commands = fx.root / 'commands'
        commands.mkdir()
        binaries = fx.second / 'files/bin'
        binaries.mkdir()

        def stub(path, body):
            path.write_text('#!/bin/bash\nset -eu\n' + body + '\n')
            path.chmod(0o755)

        stub(commands / 'findmnt', '[[ "${!#}" == *-UMU ]] || exit 1\necho ro')
        stub(commands / 'mount', 'test "$1" = --bind\ntest "$2" = "$BOTTLE"\necho bind >>"$TRACE"')
        stub(commands / 'umount', 'echo umount >>"$TRACE"')
        stub(commands / 'curl', 'exit 1')
        probe = '''
win="$BOTTLE/drive_c/windows"
test ! -L "$win/system32/shared.dll"
test ! -L "$win/syswow64/shared.dll"
test ! -e "$win/system32/winepipewire.drv"
test ! -L "$win/system32/winepipewire.drv"
cmp "$win/system32/shared.dll" "$SELECTED"
printf 'changed' >"$win/syswow64/shared.dll"
printf 'after' >"$BOTTLE/user.reg"
echo "$1" >>"$TRACE"
exit "$STATUS"
'''
        stub(binaries / 'wine', probe)
        stub(binaries / 'wineserver', '''
test ! -L "$BOTTLE/drive_c/windows/system32/shared.dll"
echo "wait:$1" >>"$TRACE"
''')
        (fx.second / 'proton').write_bytes(b'installed')
        launch = self.userdata / 'system/umu/umu-run'
        launch.parent.mkdir(parents=True)
        stub(launch, probe)
        helpers = fx.second / 'umu-batocera'
        (helpers / 'runtime-prefix.py').write_text('print("test-token")\n')
        (helpers / 'umu-root-runner.py').write_text('import os,sys\nos.execv(sys.argv[1], sys.argv[1:])\n')
        trace = fx.root / 'trace'
        env = dict(PATH=str(commands) + ':' + os.environ['PATH'], WINEPREFIX=str(self.prefix),
                   BOTTLE=str(self.prefix), SELECTED=str(self.selected), TRACE=str(trace), STATUS=str(status))
        result = subprocess.run(['bash', wrapper, argument], cwd=self.game, env=env,
                                capture_output=True, text=True, timeout=20)
        logs = '\n'.join(p.read_text() for p in (self.userdata / 'system/logs/umu-runner').glob('*.log'))
        self.assertEqual(result.returncode, status, result.stderr + logs)
        self.assertNotIn('runtime_copy_begin=', logs)
        self.assertEqual((self.prefix / 'user.reg').read_text(), 'after')
        self.assertEqual(self.changed.read_bytes(), b'changed')
        self.assertFalse(self.changed.is_symlink())
        self.assert_restored()
        return trace.read_text().splitlines(), logs

    def test_wineboot_waits_then_restores_links_even_on_failure(self):
        events, logs = self.wrapper('wineboot.exe', 7)
        self.assertEqual(events, ['wineboot.exe', 'wait:-w'])
        self.assertIn('mode=fallback-real-wine', logs)

    def test_direct_pc_application_restores_links_on_exit(self):
        events, logs = self.wrapper('play.exe', 0)
        self.assertIn('pc_game=1', logs)
        self.assertIn('bind', events)
        self.assertIn('play.exe', events)
        self.assertIn('umount', events)

    def test_finish_respects_a_replacement_with_unchanged_size_and_timestamp(self):
        pid = str(os.getpid())
        subprocess.run(self.with_runner + ['--session', pid], check=True, capture_output=True)
        self.assert_isolated()
        info = self.changed.stat()
        custom = b'x' * info.st_size
        self.changed.write_bytes(custom)
        os.utime(self.changed, ns=(info.st_atime_ns, info.st_mtime_ns))
        subprocess.run(self.with_runner + ['--finish-session', pid], check=True, capture_output=True)
        self.assert_restored()
        self.assertFalse(self.changed.is_symlink())
        self.assertEqual(self.changed.read_bytes(), custom)

    def test_recover_dead_owner_preserves_local_changes(self):
        # The shell exits before finishing the session, as on a forced stop.
        subprocess.run(['bash', '-c', '"$@" --session "$$" || exit $?; exit 0', '_', *self.with_runner],
                       check=True, capture_output=True)
        self.assert_isolated()
        self.changed.write_bytes(b'local replacement')
        subprocess.run(self.cli + ['--recover'], check=True, capture_output=True)
        self.assert_restored()
        self.assertFalse(self.changed.is_symlink())
        self.assertEqual(self.changed.read_bytes(), b'local replacement')

    def test_live_session_is_not_recovered_or_closed_by_another_owner(self):
        pid = str(os.getpid())
        subprocess.run(self.with_runner + ['--session', pid], check=True, capture_output=True)
        for action in (['--recover'], ['--finish-session', str(os.getppid())]):
            with self.subTest(action=action):
                result = subprocess.run(self.cli + action, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assert_isolated()
        subprocess.run(self.cli + ['--finish-session', pid], check=True, capture_output=True)
        self.assert_restored()
        self.assertEqual(self.changed.readlink(), self.old[self.changed])

    def test_new_driver_and_deliberate_deletion_survive_finish(self):
        pid = str(os.getpid())
        subprocess.run(self.with_runner + ['--session', pid], check=True, capture_output=True)
        self.assert_isolated()
        self.omitted.write_bytes(b'local audio driver')
        self.changed.unlink()
        subprocess.run(self.cli + ['--finish-session', pid], check=True, capture_output=True)
        self.assertFalse(self.omitted.is_symlink())
        self.assertEqual(self.omitted.read_bytes(), b'local audio driver')
        self.assertFalse(os.path.lexists(self.changed))
        self.assertEqual(self.shared.readlink(), self.old[self.shared])
