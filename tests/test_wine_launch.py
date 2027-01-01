"""Simulate the complete managed launch path without privileged mounts or a GPU."""
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import unittest

if __package__:
    from . import test_wine_integration as integration, test_runner_switch as switch, test_wine_entry as entry
else:
    import test_wine_integration as integration, test_runner_switch as switch, test_wine_entry as entry


class WineLaunch(unittest.TestCase):
    def setUp(self):
        self.fx = fx = integration.WineIntegration()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.home = fx.base / 'userdata'
        self.runner = fx.custom / integration.VANILLA
        self.logs = self.home / 'system/logs/umu-runner'
        self.program = fx.base / "My game.exe"
        self.program.touch()
        self.out = fx.base / "argv"
        script = fx.root / 'overlay/bin/wine'
        script.write_text(script.read_text().replace('/userdata', str(self.home)))
        bridge = fx.root / 'overlay/umu-batocera/umu-root-runner.py'
        bridge.write_text(bridge.read_text().replace('            ensure_ldconfig_cache()', '            pass'))
        # Put the fake wine executables into the staging fixture before sealing.
        helper = fx.root / 'helpers/wine-catalog.py'
        helper.write_text(helper.read_text().replace('                extracted.rename(payload',
            "                for cmd in ('wine', 'wineserver'):\n"
            f"                    (binary / cmd).write_text({entry.FAKE!r})\n"
            '                extracted.rename(payload'))
        fx.invoke('--install-runner', integration.VANILLA)
        integration.executable(fx.store / 'findmnt', '''#!/bin/bash
case "${!#}" in *-UMU) echo ro,bind ;; *) exit 1 ;; esac
''')
        # The real launch bridge handles argv; simulate only umu-run / pressure-vessel.
        integration.executable(fx.root.parent / 'umu-run', r'''#!/usr/bin/env python3
from pathlib import Path
import os, re, sys, subprocess
assert os.environ['UMU_LOG'] == 'debug'
assert not os.environ.get('UMU_NO_PROTON')
tool = Path(os.environ['PROTONPATH'])
vdf = (tool / 'toolmanifest.vdf').read_text()
assert '"4183110"' in vdf
command = str(tool) + re.search(r'"commandline"\s+"([^"]+)"', vdf)[1]
os.environ['STEAM_COMPAT_DATA_PATH'] = os.environ['WINEPREFIX']
sys.exit(subprocess.call([command, *sys.argv[1:]]))
''')

    def launch(self, expected):
        fx = self.fx
        args = [str(self.program), 'arg with spaces', '--key=value']
        env = dict(PATH=f'{fx.store}:' + os.environ['PATH'], OUT=str(self.out), HOME=str(fx.base),
                   ACCOUNT=pwd.getpwuid(os.getuid()).pw_name, UMU_NO_PROTON='1')
        result = subprocess.run([self.runner / 'bin/wine', *args], env=env, cwd=fx.base,
                                timeout=15, capture_output=True, text=True)
        logs = '\n'.join(path.read_text() for path in self.logs.glob('runner-*.log'))
        self.assertEqual(result.returncode, expected, result.stderr + logs)
        if expected == 23:
            call = [json.loads(line) for line in self.out.read_text().splitlines()][-2]
            self.assertEqual(call['args'], args)
            self.assertIn('x64/dxgi.dll', call['dxgi'])
            self.assertIn('x86/d3d12core.dll', call['d3d12'])
            prefix = Path(call['pfx'])
            self.assertEqual((prefix / 'drive_c/windows/system32/dxgi.dll').read_text(), 'builtin')
            self.assertFalse((prefix / '.umu-wine-graphics').exists())
            self.assertIn('runner_already_ro=', logs)
            self.assertIn('[umu-wine] graphics restored', logs)
        else:
            self.assertFalse(self.out.exists())
        return logs

    def test_launch_with_unrelated_corrupt_runner_and_repeat(self):
        other = self.fx.custom / 'GE-Proton11-11-UMU/umu-batocera'
        other.mkdir(parents=True)
        (other / 'integrity.sha256').write_text('bad')
        self.assertIn('unrelated_runner_integrity_mismatch=', self.launch(23))
        self.launch(23)
        self.assertEqual(self.out.read_text().count('"wineboot"'), 1)

    def test_missing_manifest_truncated_manifest_and_modified_dll_block_execution(self):
        manifest = self.runner / 'umu-batocera/integrity.sha256'
        original = manifest.read_text()
        manifest.unlink()
        self.launch(90)
        manifest.write_text(original.splitlines()[0] + '\n')
        self.launch(90)
        manifest.write_text(original)
        (self.runner / 'graphics/dxvk/x64/dxgi.dll').write_bytes(b'changed')
        self.launch(90)


class WineSwitch(unittest.TestCase):
    def setUp(self):
        self.fx = fx = switch.RunnerSwitchTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.old.unlink()
        (fx.source / 'user.reg').write_text('before')
        self.wine = fx.runners / integration.VANILLA
        fx.second.rename(self.wine)
        shutil.rmtree(self.wine / 'files/share')
        (self.wine / 'wine-components.json').write_text('{}')
        self.windows = fx.source / switch.WINDOWS

    def test_return_preserves_graphics_links_both_directions_and_abis(self):
        fx = self.fx
        providers = {}
        for folder, (arch, machine) in switch.ARCH.items():
            abi = 'x64' if folder == 'system32' else 'x32'
            for group, name in (('dxvk', 'dxgi.dll'), ('vkd3d-proton', 'd3d12.dll')):
                paths = {fx.first: fx.first / 'files/lib/wine' / group / arch / name,
                         self.wine: self.wine / 'graphics' / group / abi / name}
                for runner, path in paths.items():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(switch.pe(machine, runner.name + group + arch))
                providers[Path(folder) / name] = paths
        for origin, target in ((fx.first, self.wine), (self.wine, fx.first)):
            for rel, paths in providers.items():
                link = self.windows / rel
                link.unlink(missing_ok=True)
                link.symlink_to(paths[origin])
            fx.guard(target, compressed=False)
            fx.session(target)
            for rel, paths in providers.items():
                private = fx.runtime / switch.WINDOWS / rel
                self.assertFalse(private.is_symlink())
                self.assertEqual(private.read_bytes(), paths[target].read_bytes())
                self.assertEqual((self.windows / rel).readlink(), paths[origin])

    def test_guard_recovers_interrupted_wine_before_proton(self):
        fx = self.fx
        dll = self.windows / 'system32/dxgi.dll'
        state = fx.source / '.umu-wine-graphics'
        state.mkdir()
        (state / 'system32.dxgi.dll.original').write_bytes(b'original')
        marker = state / 'system32.dxgi.dll'
        marker.symlink_to(self.wine / 'graphics/dxvk/x64/dxgi.dll')
        dll.symlink_to(os.path.relpath(marker, dll.parent))
        fx.guard(fx.first, compressed=False)
        self.assertFalse(state.exists())
        self.assertEqual(dll.read_bytes(), b'original')
