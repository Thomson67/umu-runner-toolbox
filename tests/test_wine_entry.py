import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'toolbox/overlay/umu-batocera/wine-entry.py'

FAKE = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
pfx = Path(os.environ["WINEPREFIX"])
system = pfx / "drive_c/windows/system32"
wow = system.parent / "syswow64"
def read(path):
    return path.read_text() if path.is_file() else None
record = dict(program=Path(sys.argv[0]).name, args=sys.argv[1:], cwd=os.getcwd(),
              overrides=os.environ.get("WINEDLLOVERRIDES"), pfx=str(pfx),
              server=os.environ.get("WINESERVER"), path=os.environ.get("PATH"),
              dxgi=read(system / "dxgi.dll"), d3d12=read(wow / "d3d12core.dll"))
with open(os.environ["OUT"], "a") as out:
    print(json.dumps(record), file=out)
if record["program"] == "wineserver":
    if sys.argv[1] == "-k":
        Path(os.environ["OUT"] + ".stopped").touch()
    sys.exit(0)
if sys.argv[1] == "wineboot":
    (pfx / "system.reg").write_text("#arch=win64")
    (pfx / "drive_c/users" / os.environ["ACCOUNT"]).mkdir(exist_ok=True)
    for folder in (system, wow):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "dxgi.dll").write_text("builtin")
    sys.exit(int(os.environ.get("BOOT_RC", 0)))
assert os.environ.get("WINELOADER") is None
assert os.environ.get("WINEDLLPATH") is None
if os.environ.get("EDIT"):
    path = system / "dxgi.dll"
    path.unlink()
    path.write_text("changed")
if os.environ.get("PAUSE"):
    Path(os.environ["OUT"] + ".ready").touch()
    while not Path(os.environ["OUT"] + ".stopped").exists():
        time.sleep(0.05)
sys.exit(23)
'''


class WineEntry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "runner A"
        self.entry = self.root / 'umu-batocera/wine-entry.py'
        self.entry.parent.mkdir(parents=True)
        shutil.copy(SOURCE, self.entry)
        binary = self.root / 'files/bin'
        binary.mkdir(parents=True)
        for name in ('wine', 'wineserver'):
            path = binary / name
            path.write_text(FAKE)
            path.chmod(0o755)
        (self.root / 'wine-components.json').write_text(json.dumps({
            'runner': 'Wine-Vanilla-11.18-UMU', 'wine': '11.18', 'family': 'vanilla',
            'dxvk': 'v3.2.1', 'vkd3d-proton': 'v3.2'
        }))
        for abi in ('x32', 'x64'):
            for component, names in [('dxvk', ('dxgi', 'd3d8', 'd3d9', 'd3d10core', 'd3d11')),
                                     ('vkd3d-proton', ('d3d12', 'd3d12core'))]:
                folder = self.root / 'graphics' / component / abi
                folder.mkdir(parents=True)
                for name in names:
                    (folder / (name + '.dll')).write_text(component + '-' + abi)
        self.base = Path(tmp.name) / 'new prefix'
        self.base.mkdir()
        self.pfx = self.base / 'pfx'
        self.system = self.pfx / 'drive_c/windows/system32'
        self.users = self.pfx / 'drive_c/users'
        self.user = pwd.getpwuid(os.getuid()).pw_name
        self.out = self.base / 'out'
        self.env = dict(os.environ, ACCOUNT=self.user, OUT=str(self.out), WINEPREFIX=str(self.base),
                        STEAM_COMPAT_DATA_PATH=str(self.base), WINELOADER='/wrong/wine',
                        WINEDLLPATH='/wrong/lib', WINEDLLOVERRIDES='*D3D9=b;foo,dxgi.dll=n')
        self.env.pop('UMU_WINE_GRAPHICS', None)
        self.argv = ['game with spaces.exe', '--one', 'a;b', '$VAR', '']
        self.cmd = [sys.executable, '-I', str(self.entry)]
        self.run_dir = self.base / 'game space'
        self.run_dir.mkdir()

    def invoke(self, rc=23, args=None):
        proc = subprocess.run(self.cmd + (args or self.argv), cwd=self.run_dir, env=self.env,
                              capture_output=True, timeout=8, text=True)
        self.assertEqual(proc.returncode, rc, proc.stderr)
        return proc.stderr

    def launched(self):
        return [json.loads(row) for row in self.out.read_text().splitlines()]

    def initialized(self, arch='win64'):
        self.system.mkdir(parents=True)
        (self.pfx / 'system.reg').write_text('#arch=' + arch + '\n')
        (self.system / 'dxgi.dll').write_text('custom')

    def test_fresh_wow64_prefix_and_real_server_barrier(self):
        stderr = self.invoke()
        self.assertIn('graphics active (14 DLLs)', stderr)
        boot, first_wait, game, last_wait = self.launched()
        self.assertEqual(boot['args'], ['wineboot', '-i'])
        self.assertEqual(first_wait['args'], ['-w'])
        self.assertEqual(game['args'], self.argv)
        self.assertEqual(game['cwd'], str(self.run_dir))
        self.assertEqual(game['pfx'], str(self.pfx))
        self.assertEqual(game['server'], str(self.root / 'files/bin/wineserver'))
        self.assertEqual(game['path'].split(':')[0], str(self.root / 'files/bin'))
        self.assertEqual(game['dxgi'], 'dxvk-x64')
        self.assertEqual(game['d3d12'], 'vkd3d-proton-x32')
        self.assertEqual(game['overrides'], '*D3D9=b;foo,dxgi.dll=n;d3d10core,d3d11,d3d12,d3d12core,d3d8=n,b')
        self.assertEqual(last_wait['args'], ['-w'])
        self.assertEqual(last_wait['program'], 'wineserver')
        self.assertEqual(last_wait['dxgi'], 'dxvk-x64')
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'builtin')
        self.assertFalse(os.path.lexists(self.system / 'd3d12.dll'))
        self.assertFalse((self.pfx / '.umu-wine-graphics').exists())
        self.assertTrue((self.users / 'steamuser').samefile(self.users / self.user))

    def test_existing_bottle_reuses_steamuser_and_preserves_links(self):
        self.initialized()
        (self.users / 'steamuser').mkdir(parents=True)
        (self.system / 'd3d12.dll').symlink_to('custom-link')
        self.invoke()
        game, _ = self.launched()
        self.assertEqual(game['args'], self.argv)
        self.assertTrue((self.users / self.user).samefile(self.users / 'steamuser'))
        self.assertEqual(os.readlink(self.system / 'd3d12.dll'), 'custom-link')
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'custom')

    def test_pure_32bit_and_overrides(self):
        self.initialized('win32')
        self.invoke()
        self.assertEqual(self.launched()[0]['dxgi'], 'dxvk-x32')
        self.assertIsNone(self.launched()[0]['d3d12'])

    def test_legacy_dxvk_keeps_stock_d3d12(self):
        self.initialized()
        (self.system / 'd3d12.dll').write_text('legacy')
        (self.root / 'wine-components.json').write_text(json.dumps({
            'runner': 'Wine-TKG-7.0-fsync-UMU', 'wine': '7.0-fsync', 'family': 'tkg',
            'dxvk': 'v1.10.3', 'vkd3d-proton': 'v3.0a', 'vkd3d_enabled': False
        }))
        self.assertIn('VKD3D-Proton disabled', self.invoke())
        game = self.launched()[0]
        self.assertEqual(game['dxgi'], 'dxvk-x64')
        self.assertNotIn('d3d12', game['overrides'])
        self.assertEqual((self.system / 'd3d12.dll').read_text(), 'legacy')

    def test_rejects_broken_metadata_before_launch(self):
        path = self.root / 'wine-components.json'
        path.write_text('[]')
        self.assertIn('invalid Wine runner metadata', self.invoke(rc=72))
        path.unlink()
        path.symlink_to(self.base)
        self.assertIn('metadata file', self.invoke(rc=72))
        self.assertFalse(self.out.exists())

    def test_opt_out_and_legacy_prefix(self):
        self.pfx.symlink_to('.')
        self.initialized()
        self.env['UMU_WINE_GRAPHICS'] = '0'
        self.invoke()
        game = self.launched()[0]
        self.assertEqual(game['dxgi'], 'custom')
        self.assertEqual(game['pfx'], str(self.base))
        self.assertEqual(game['overrides'], self.env['WINEDLLOVERRIDES'])

    def test_boot_failure_stops_and_propagates(self):
        self.env['BOOT_RC'] = '5'
        self.invoke(rc=5)
        self.assertEqual(len(self.launched()), 2)
        self.assertFalse((self.pfx / '.umu-wine-graphics').exists())

    def test_no_partial_install_when_library_is_missing(self):
        self.initialized()
        (self.root / 'graphics/vkd3d-proton/x64/d3d12core.dll').unlink()
        self.assertIn('missing or redirected', self.invoke(rc=72))
        self.assertFalse(self.out.exists())
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'custom')

    def test_keeps_existing_unix_and_steam_profiles_separate(self):
        self.initialized()
        for user in ('steamuser', self.user):
            (self.users / user).mkdir(exist_ok=True, parents=True)
            (self.users / user / 'save').write_text(user)
        self.invoke()
        for user in ('steamuser', self.user):
            self.assertFalse((self.users / user).is_symlink())
            self.assertEqual((self.users / user / 'save').read_text(), user)

    def test_refuses_redirected_system_and_prefix(self):
        external = self.base / 'external'
        external.mkdir()
        self.pfx.symlink_to(external)
        self.invoke(rc=72)
        self.pfx.unlink()
        self.system.parent.mkdir(parents=True)
        self.system.symlink_to(external)
        self.invoke(rc=72)
        self.assertEqual(list(external.iterdir()), [])
        self.assertFalse(self.out.exists())

    def test_invalid_journal_never_restores_through_symlink(self):
        self.initialized()
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'dxgi.dll').write_text('must stay')
        (self.system.parent / 'syswow64').symlink_to(outside)
        state = self.pfx / '.umu-wine-graphics'
        state.mkdir()
        (state / 'syswow64.dxgi.dll').symlink_to('marker')
        (state / 'syswow64.dxgi.dll.original').write_text('saved')
        self.invoke(rc=72, args=['--recover', str(self.pfx)])
        self.assertEqual((outside / 'dxgi.dll').read_text(), 'must stay')
        self.assertEqual((state / 'syswow64.dxgi.dll.original').read_text(), 'saved')

    def test_modified_files_are_preserved(self):
        self.initialized()
        self.env['EDIT'] = '1'
        self.invoke()
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'changed')
        backup, = self.pfx.glob('.umu-preserved-*/system32.dxgi.dll')
        self.assertEqual(backup.read_text(), 'custom')

    def test_concurrent_launch_is_refused(self):
        self.initialized()
        fd = os.open(self.pfx, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.invoke(rc=72)
            self.assertFalse(self.out.exists())
        finally:
            os.close(fd)

    def start_paused(self):
        self.env['PAUSE'] = '1'
        child = subprocess.Popen(self.cmd + self.argv, cwd=self.run_dir, env=self.env,
                                 start_new_session=True, stderr=subprocess.DEVNULL)
        def cleanup():
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=3)
        self.addCleanup(cleanup)
        for _ in range(150):
            if Path(str(self.out) + '.ready').exists():
                return child
            time.sleep(0.02)
        self.fail('game process never started')

    def test_interrupted_launch_then_recovery(self):
        self.initialized()
        child = self.start_paused()
        self.invoke(rc=72, args=['--recover', str(self.pfx)])
        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=3)
        self.assertTrue((self.pfx / '.umu-wine-graphics').exists())
        for _ in range(2):
            self.invoke(rc=0, args=['--recover', str(self.pfx)])
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'custom')
        self.assertEqual(len(list(self.system.iterdir())), 1)

    def test_termination_stops_server_then_restores(self):
        self.initialized()
        child = self.start_paused()
        child.terminate()
        self.assertEqual(child.wait(timeout=4), 143)
        self.assertEqual([x['args'] for x in self.launched()], [self.argv, ['-k'], ['-w']])
        self.assertEqual((self.system / 'dxgi.dll').read_text(), 'custom')


if __name__ == '__main__':
    unittest.main()
