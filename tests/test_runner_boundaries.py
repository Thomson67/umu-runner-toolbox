"""Exercise the actual guard, launch wrapper and upgrade routines in a sandbox."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'toolbox'
WRAPPER = (TOOL / 'overlay/bin/wine').read_text()
MANAGER = (TOOL / 'umu-toolbox.sh').read_text()


class RunnerBoundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.custom = self.root / 'custom'
        self.runner = self.custom / 'GE-Proton11-16-UMU'
        self.runner.mkdir(parents=True)
        self.bin = self.root / 'commands'
        self.bin.mkdir()
        self.env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'])
        self.logs = self.root / 'log'

    def stub(self, name, body):
        path = self.bin / name
        path.write_text('#!/bin/bash\n' + body + '\n')
        path.chmod(0o755)

    def test_guard_does_not_visit_other_runners_bottles(self):
        rom = self.root / 'A game.pc'
        rom.mkdir()
        bottles = self.root / 'wine-bottles'
        markers = []
        for name in (self.runner.name, 'other-UMU'):
            win = bottles / name / (rom.name + '.wine') / 'drive_c/windows'
            win.mkdir(parents=True)
            marker = win / 'Fonts/example.ttf'
            marker.parent.mkdir()
            marker.symlink_to(self.custom / 'removed/share/fonts/example.ttf')
            markers.append(marker)
        self.stub('batocera-settings-get', 'echo ' + self.runner.name)
        guard = (TOOL / 'hooks/runner-guard.sh').read_text()
        start = guard.index('    # Detach old runner DLL links')
        part = guard[start:guard.index('    ;;', start)]
        part = part.replace('/userdata/system/wine-bottles/windows', str(bottles))
        setup = 'set -u; ROOT="$1"; HELPER="$2"; LOG="$3"; log() { :; }\n'
        helper = TOOL / 'overlay/umu-batocera/prefix-isolation.py'
        subprocess.run(['bash','-c', setup + part,'_',self.custom,helper,self.logs,'_',rom],
                       env=self.env, check=True)
        self.assertFalse(markers[0].is_symlink())
        self.assertTrue(markers[1].is_symlink())

    def test_isolation_uses_the_mounted_prefix_or_the_standalone_pfx(self):
        prefix = self.root / 'compat'
        prefix.mkdir()
        actual = self.root / 'Test Game.wine'
        actual.mkdir()
        helper = self.runner / 'umu-batocera/prefix-isolation.py'
        helper.parent.mkdir()
        helper.write_text('import sys\nprint(sys.argv[1])\n')
        start = WRAPPER.index('isolate_application_prefix() {')
        block = WRAPPER[start:WRAPPER.index('if ! isolate_application_prefix;', start)]
        setup = 'set -u; PREFIX="$1"; EMBEDDED_PREFIX="$2"; PFX_BIND_SOURCE="$2"; RUNNER_DIR="$3"; LOG="$4"; log() { :; }\n'
        def run(embedded):
            self.logs.write_text('')
            subprocess.run(['bash','-c',setup + block + 'isolate_application_prefix', '_',
                            prefix, embedded, self.runner, self.logs], check=True)
            return self.logs.read_text().strip()
        self.assertEqual(run(''), '')
        self.assertEqual(run(actual), str(actual))
        (prefix/'pfx').mkdir()
        self.assertEqual(run(''), str(prefix/'pfx'))
        (prefix/'pfx').rmdir()
        (prefix/'pfx').symlink_to(actual)
        with self.assertRaises(subprocess.CalledProcessError):
            run('')

    def test_sync_and_integrity_do_not_overwrite_linked_runner_files(self):
        userdata = self.root / 'userdata'
        dest = userdata / 'system/umu/toolbox'
        shutil.copytree(TOOL, dest)
        custom = userdata / 'system/wine/custom'
        current = custom / self.runner.name
        peer = self.root / 'peer'
        peer.mkdir()
        shutil.copytree(TOOL / 'overlay', current)
        helper = current / 'umu-batocera/prefix-isolation.py'
        helper.write_bytes(b'old helper')
        os.link(helper, peer/'old')
        manifest = current / 'umu-batocera/integrity.sha256'
        original = hashlib.sha256(b'old helper').hexdigest() + '  umu-batocera/prefix-isolation.py\n'
        manifest.write_text(original)
        os.link(manifest, peer/'manifest')
        redirect = custom / 'dwproton-other-UMU'
        redirect.mkdir()
        (redirect/'bin').symlink_to(peer)
        shutil.copytree(current/'umu-batocera', redirect/'umu-batocera')
        self.stub('pgrep','exit 1')
        self.stub('findmnt','exit 1')
        self.stub('dialog','exit 0')
        launcher = dest / 'umu-toolbox.sh'
        launcher.write_text(MANAGER.replace('/userdata',str(userdata)))
        subprocess.run(['bash',launcher], check=True, env=dict(self.env, UMU_TOOLBOX_INSTALL_SYNC='1'))
        self.assertEqual((peer/'old').read_bytes(), b'old helper')
        self.assertEqual((peer/'manifest').read_text(), original)
        self.assertFalse((peer/'wine').exists())
        self.assertEqual(helper.read_bytes(), (TOOL/'overlay/umu-batocera/prefix-isolation.py').read_bytes())
        subprocess.run(['sha256sum','-c',manifest], cwd=current, check=True, capture_output=True)

    def test_uninstall_detects_active_runner_helpers(self):
        proc = MANAGER[MANAGER.index('umu_process_active() {'):MANAGER.index('runner_has_runtime_mount() {')]
        check = MANAGER[MANAGER.index('umu_uninstall_active() {'):MANAGER.index('uninstall_toolbox_only() {')]
        self.stub('pgrep', 'printf "%s\\n" "$SAMPLE" | grep -Eq -- "$2"')
        self.stub('findmnt','exit 1')
        for family in ('GE-Proton11-16', 'GDK-Proton11', 'Proton-CachyOS-11', 'proton-EM-1', 'dwproton-1'):
            sample = '/userdata/system/wine/custom/' + family + '-UMU/files/bin/wineserver -w'
            subprocess.run(['bash','-c',proc + check + 'umu_uninstall_active'],
                           env=dict(self.env,SAMPLE=sample), check=True)

    def test_branch_installer_preserves_settings_and_synchronizes_runner(self):
        import zipfile
        userdata = self.root / 'userdata'
        dest = userdata / 'system/umu/toolbox'
        config = dest / 'config/language'
        config.parent.mkdir(parents=True)
        config.write_text('fr')
        (dest / 'VERSION').write_text('0.13.21')
        runner = userdata / 'system/wine/custom' / self.runner.name
        shutil.copytree(TOOL / 'overlay', runner)
        helper = runner / 'umu-batocera/prefix-isolation.py'
        helper.write_bytes(b'old helper')
        for extra in ('umu-splash.py', 'prefix-copy.py', 'direct-save.py'):
            (runner/'umu-batocera'/extra).unlink()
        (dest / 'config/splash-logo.png').write_bytes(b'custom')
        (dest / 'config/splash-mode').write_text('always')
        manifest = runner / 'umu-batocera/integrity.sha256'
        manifest.write_text(hashlib.sha256(b'old helper').hexdigest() + '  umu-batocera/prefix-isolation.py\n')
        branch = 'test-integration'
        base = 'umu-runner-toolbox-' + branch + '/'
        package = self.root / 'branch.zip'
        with zipfile.ZipFile(package,'w') as archive:
            for file in [ROOT / 'packaging/install.sh', *TOOL.rglob('*')]:
                if not file.is_file() or '__pycache__' in file.parts:
                    continue
                name = str(file.relative_to(ROOT))
                data = file.read_bytes()
                if name in ('packaging/install.sh','toolbox/umu-toolbox.sh'):
                    data = data.replace(b'/userdata', bytes(userdata))
                if name == 'toolbox/helpers/install-scraper-assets.sh':
                    data = b'#!/bin/bash\nexit 0\n'
                info = zipfile.ZipInfo(base + name)
                info.external_attr = (file.stat().st_mode & 0xffff) << 16
                archive.writestr(info, data)
        self.stub('id','echo 0')
        self.stub('pgrep','exit 1')
        self.stub('findmnt','exit 1')
        self.stub('dialog','exit 0')
        self.stub('curl', 'set -eu\n[ "${!#}" = "$EXPECTED" ] || exit 31\n'
                  'while [ "$1" != -o ]; do shift; done\ncp "$PACKAGE" "$2"')
        url = 'https://github.com/Thomson67/umu-runner-toolbox/archive/refs/heads/' + branch + '.zip'
        env = dict(self.env, UMU_INSTALL_CHANNEL=branch, PACKAGE=str(package), EXPECTED=url)
        result = subprocess.run(['bash',ROOT / 'install.sh'], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(config.read_text(), 'fr')
        self.assertEqual((dest / 'config/splash-logo.png').read_bytes(), b'custom')
        self.assertEqual((dest / 'config/splash-mode').read_text(), 'always')
        for extra in ('umu-splash.py', 'prefix-copy.py', 'direct-save.py'):
            self.assertEqual((runner/'umu-batocera'/extra).read_bytes(),
                             (TOOL/'overlay/umu-batocera'/extra).read_bytes())
            self.assertIn('  umu-batocera/' + extra, manifest.read_text())
        self.assertEqual((dest/'VERSION').read_bytes(), (ROOT/'VERSION').read_bytes())
        self.assertEqual(helper.read_bytes(), (TOOL / 'overlay/umu-batocera/prefix-isolation.py').read_bytes())
        self.assertEqual(len(list((dest.parent/'backups').glob('toolbox-v0.13.21-*'))), 1)
        subprocess.run(['sha256sum','-c',manifest], cwd=runner, check=True, capture_output=True)
