from contextlib import ExitStack
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1]/'toolbox/artitux/session.py'
spec = importlib.util.spec_from_file_location('artitux',path)
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)


class SessionTest(unittest.TestCase):
    def test_library_selection(self):
        wrapper = (path.parents[1] / "overlay/bin/wine").read_text()
        start = wrapper.index('artitux_enabled="')
        end = wrapper.index('if [ "$artitux_enabled" = 1 ]; then', start)
        shell = wrapper[start:end] + '\nprintf "%s/%s" "$artitux_enabled" "$artitux_library"'
        cases = [
            ({}, "0/Artitux.so"),
            ({"UMU_LINUWUX": "1"}, "1/LinUwUx.so"),
            ({"UMU_ARTITUX": "1"}, "1/Artitux.so"),
            ({"UMU_ARTITUX": "1", "UMU_ARTITUX_LIBRARY": "LinUwUx.so"}, "1/LinUwUx.so"),
            ({"UMU_ARTITUX": "0", "UMU_LINUWUX": "1"}, "1/LinUwUx.so"),
        ]
        for env, expected in cases:
            with self.subTest(env=env):
                self.assertEqual(subprocess.check_output(["bash", "-uc", shell], env=env,
                                                         text=True), expected)

    def test_refuse_busy_kvm(self):
        with tempfile.TemporaryDirectory() as work:
            modules = Path(work)
            (modules/'kvm_amd').mkdir()
            (modules/'kvm_amd/refcnt').write_text('1')
            with patch.object(session,'MODULES',modules), patch.object(session,'run') as cmd:
                with self.assertRaises(RuntimeError), ExitStack() as fin:
                    session.kernel(fin,modules)
                cmd.assert_not_called()

    def test_restore_after_partial_load(self):
        with tempfile.TemporaryDirectory() as work:
            modules = Path(work)
            (modules/'kvm_amd').mkdir()
            (modules/'kvm_amd/refcnt').write_text('0')
            calls = []
            def run(*cmd):
                calls.append(cmd)
                if cmd[0]=='insmod' and cmd[1].stem=='artitux_kmod':
                    raise RuntimeError('test')
            with patch.object(session,'MODULES',modules), patch.object(session,'run',run), patch.object(session,'unload',lambda name:calls.append(('unload',name))):
                with self.assertRaises(RuntimeError), ExitStack() as fin:
                    session.kernel(fin,modules)
            self.assertEqual(calls[-2:],[('unload','cpuid_fault_emulation'),('modprobe','kvm_amd')])

    def test_select_bundled_kernels(self):
        import hashlib
        import json
        manifests = [(path.parent, json.loads(path.read_text()))
                     for path in (session.HERE/'modules').glob('*/compat.json')]
        for version, kernel in [('44 2026/11/16 19:17', '7.2.8'),
                                ('43.1 2026/05/28 21:53', '6.18.16')]:
            host = dict(version=version, kernel=kernel, arch='x86-64-v3',
                        machine='x86_64', vendor='AuthenticAMD', flags=['svm'])
            directory, spec = session.select_bundle(host, manifests)
            for name in session.MODULE_NAMES:
                self.assertEqual(hashlib.sha256((directory/(name+'.ko')).read_bytes()).hexdigest(),
                                 spec['sha256'][name])
            for key in host:
                with self.subTest(version=version, key=key), self.assertRaises(RuntimeError):
                    session.select_bundle({**host, key: [] if key=='flags' else 'unknown'}, manifests)

    def test_xorg_43_1_image_checks(self):
        self.check_xorg_image(
            '43.1 2026/05/29 04:36', '6.18.16',
            'cada43ce69957ab551a171915ac023a560e521066b8711f82938f389b736ec4f')

    def test_xorg_44_image_checks(self):
        self.check_xorg_image(
            '44 2026/11/16 12:25', '7.2.8',
            '6ad7c82af98a5459ff972c9653ba8da95b2e4a351d05429a13489913b00109ff')

    def check_xorg_image(self, version, release, expected_sha256):
        import hashlib
        import json
        directory = session.HERE / 'modules' / f'v{version.split()[0]}-{release}-x86-64-v3'
        bundle = json.loads((directory / 'compat.json').read_text())
        host = dict(version=version, kernel=release, arch='x86_64',
                    machine='x86_64', vendor='AuthenticAMD', flags=['svm'])
        image, = [entry for entry in bundle['additional_images']
                  if entry['version'] == version and entry['arch'] == host['arch']]
        self.assertEqual(image['kernel_sha256'], expected_sha256)
        # A v3 build timestamp alone must never qualify a generic image.
        with self.assertRaisesRegex(RuntimeError, 'Aucun lot'):
            session.select_bundle({**host, 'version': bundle['version']}, [(directory, bundle)])
        with tempfile.TemporaryDirectory() as work, ExitStack() as stack:
            root = Path(work)
            kernel = root / 'linux'
            loader = root / 'ld-linux-x86-64.so.2'
            loader.touch()
            kernel.write_bytes(b'known test image')
            image['kernel_sha256'] = hashlib.sha256(kernel.read_bytes()).hexdigest()
            modules = root / 'modules' / directory.name
            modules.mkdir(parents=True)
            (modules / 'compat.json').write_text(json.dumps(bundle))
            for name in session.MODULE_NAMES:
                (modules / (name+'.ko')).symlink_to(directory / (name+'.ko'))
            for key, value in [('HERE', root), ('BOOT_KERNEL', kernel), ('GLIBC_LOADERS', (loader,))]:
                stack.enter_context(patch.object(session, key, value))
            stack.enter_context(patch.object(session, 'identify_host', return_value=host))
            probe = stack.enter_context(patch.object(session.sp, 'check_output'))
            probe.side_effect = ['  x86-64-v3 (supported, searched)\n', bundle['vermagic'], bundle['vermagic']]
            self.assertEqual(session.modules_for_host(), modules)
            self.assertEqual(probe.call_args_list[0].args[0], [loader, '--help'])
            self.assertEqual(probe.call_args_list[0].kwargs['env'], {'LC_ALL': 'C'})
            self.assertEqual([call.args[0][:3] for call in probe.call_args_list[1:]],
                             [['modinfo', '-F', 'vermagic']] * 2)
            probe.reset_mock(side_effect=True)
            probe.return_value = '  x86-64-v3\n  x86-64-v2 (supported, searched)\n'
            with self.assertRaisesRegex(RuntimeError, 'niveau CPU'):
                session.modules_for_host()
            loader.unlink()
            probe.reset_mock()
            with self.assertRaisesRegex(RuntimeError, 'niveau CPU'):
                session.modules_for_host()
            kernel.write_bytes(b'other image')
            with self.assertRaisesRegex(RuntimeError, 'empreinte'):
                session.modules_for_host()
            probe.assert_not_called()
            kernel.unlink()
            with self.assertRaises(FileNotFoundError):
                session.modules_for_host()
            for key in host:
                other = {**host, key: [] if key == 'flags' else 'unknown'}
                with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, 'Aucun lot'):
                    session.select_bundle(other, [(modules, bundle)])

    def test_incompatible_popup_before_kernel_setup(self):
        import sys
        with patch.object(sys,'argv',['session.py','--check-host']), patch.object(session,'modules_for_host',side_effect=RuntimeError('CPU incompatible')), patch.object(session.shutil,'which',return_value='/usr/bin/yad'), patch.object(session.sp,'run') as command, patch.object(session,'kernel') as kernel:
            command.return_value.returncode = 0
            self.assertEqual(session.main(),78)
            self.assertIn('CPU incompatible',command.call_args.args[0])
            self.assertEqual(command.call_args.args[0][0],'yad')
            kernel.assert_not_called()

    def test_native_savedir_optional_in_both_formats(self):
        with tempfile.TemporaryDirectory() as work:
            seed = Path(work)
            game = seed/'drive_c/game'
            for ext in ('.wine','.wsquashfs'):
                for config in ('DIR=drive_c/game\n','SAVEDIR=\n','SAVEDIR=   \r\n', 'SAVEDIR=drive_c/users/user/Documents\n'):
                    with self.subTest(ext=ext, config=config):
                        (seed/'autorun.cmd').write_text(config)
                        self.assertEqual(session.native_savedir(seed,game,'Example'+ext),'')
            dest = seed/'drive_c/users/player'
            dest.parent.mkdir(parents=True)
            dest.symlink_to('/userdata/saves/windows/Example')
            (seed/'autorun.cmd').write_text('SAVEDIR=drive_c/users/player/\n')
            self.assertEqual(session.native_savedir(seed,game,'Example.wsquashfs'),'drive_c/users/player/')

    def test_player_uses_runner_prefix_without_a_savedir(self):
        import os
        with tempfile.TemporaryDirectory() as work, ExitStack() as fin:
            root = Path(work)
            seed = root/'materialized'
            game = seed/'drive_c/game'
            game.mkdir(parents=True)
            (game/'demo.exe').touch()
            (game/'Artitux.so').write_bytes(b'fixture')
            base = root/'compat'
            base.mkdir()
            # Simulate the shared directory identity of a bind without root.
            (base/'pfx').symlink_to(seed)
            config = {'WINEPREFIX':str(base),'XDG_RUNTIME_DIR':work}
            fin.enter_context(patch.dict(os.environ, config))
            fin.callback(os.chdir,os.getcwd())
            fin.enter_context(patch.object(session.runpy,'run_path',return_value={
                'apply_cpu_affinity':lambda:None,'have_lzma':lambda:True}))
            write = fin.enter_context(patch.object(Path,'write_text',autospec=True))
            launch = fin.enter_context(patch.object(os,'execv'))
            os.environ.pop('ARTITUX_VBS20', None)
            for ext in ('.wine','.wsquashfs'):
                for mode, policy in ((None,'umip'),('0','umip'),('1','umip xcr0')):
                    with self.subTest(ext=ext, mode=mode), patch.dict(os.environ):
                        if mode is not None:
                            os.environ['ARTITUX_VBS20'] = mode
                        session.player(['Example'+ext,str(seed),str(game),work,'umu-run','demo.exe','','Artitux.so'])
                        write.assert_called_with(Path('/dev/artitux'),policy+'\n')
                        self.assertEqual(os.environ.get('ARTITUX_VBS20'),mode)
                        exe = Path(launch.call_args.args[1][-1])
                        self.assertTrue(exe.samefile(game/'demo.exe'))
                        self.assertTrue(Path(os.environ['STEAM_COMPAT_DATA_PATH'],'pfx').samefile(seed))

    def test_archive_prefix_skips_private_launcher_config(self):
        import os
        with tempfile.TemporaryDirectory() as work, ExitStack() as fin:
            root = Path(work)
            seed = root/'seed'
            game = root/'game'
            game.mkdir()
            (game/'demo.exe').touch()
            (game/'Artitux.so').write_bytes(b'fixture')
            tools_dir = seed/'drive_c/tools'
            tools_dir.mkdir(parents=True)
            (tools_dir/'autorun.cmd').write_text('game script')
            autorun = seed/'autorun.cmd'
            autorun.write_text('SAVEDIR=drive_c/save\n')
            autorun.chmod(0)
            target = Path('/userdata/saves/windows/Example')
            (seed/'drive_c/save').symlink_to(target)
            fin.enter_context(patch.dict(os.environ, {'HOME':work, 'XDG_RUNTIME_DIR':work}, clear=True))
            fin.callback(os.chdir,os.getcwd())
            fin.enter_context(patch.object(session.runpy,'run_path',return_value={
                'apply_cpu_affinity':lambda:None,'have_lzma':lambda:True}))
            fin.enter_context(patch.object(os,'access', return_value=True))
            fin.enter_context(patch.object(Path,'write_text',autospec=True))
            launch = fin.enter_context(patch.object(os,'execv'))
            session.player(['Example.wsquashfs',str(seed),str(game),work,'umu-run',
                            'demo.exe','drive_c/save','Artitux.so'])
            launch.assert_called_once()
            pfx = Path(os.environ['WINEPREFIX'])/'pfx'
            self.assertFalse(os.path.lexists(pfx/'autorun.cmd'))
            self.assertEqual((pfx/'drive_c/save').readlink(),target)
            self.assertEqual((pfx/'drive_c/tools/autorun.cmd').read_text(),'game script')
            self.assertEqual(autorun.stat().st_mode & 0o777, 0)
            os.environ.pop('WINEPREFIX')
            os.environ.pop('LD_PRELOAD')
            with patch.object(session.sp, 'run') as check:
                session.player(['Example.wsquashfs', str(seed), str(game), work, 'umu-run',
                                'demo.exe', 'drive_c/save', 'Artitux.so'])
                check.assert_called_once()
                self.assertEqual(check.call_args.args[0][3], pfx)
                self.assertEqual(check.call_args.args[0][-2:], ['--selected-runner', work])
                self.assertTrue(check.call_args.kwargs['check'])
