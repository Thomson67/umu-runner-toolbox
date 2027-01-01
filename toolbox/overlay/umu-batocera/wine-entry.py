#!/usr/bin/python3 -I
"""UMU compatibility tool entry point for standalone Wine, inside Steam Runtime."""
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import signal
import subprocess
import sys
import uuid


ROOT = Path(__file__).resolve().parents[1]
JOURNAL = '.umu-wine-graphics'
COMPONENTS = {
    'dxvk': ('d3d8', 'd3d9', 'd3d10core', 'd3d11', 'dxgi'),
    'vkd3d-proton': ('d3d12', 'd3d12core'),
}
DLLS = {name + '.dll' for modules in COMPONENTS.values() for name in modules}
SYSTEM_DIRS = ('system32', 'syswow64')


def log(message):
    print(f'[umu-wine] {message}', file=sys.stderr, flush=True)


def directory(path, create=False):
    """Check every parent separately before traversing Wine-owned files."""
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f'not a real directory: {path}')
    return path


def system_path(prefix, name):
    drive = directory(prefix / 'drive_c')
    windows = directory(drive / 'windows')
    return directory(windows / name)


def profile(prefix):
    # Stock Wine names the account after getpwuid(), whereas Proton uses
    # steamuser. Never merge existing users, or replace external save links.
    try:
        user = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        log('no account name for current UID, leaving profile links unchanged')
        return
    if not user or user in ('.', '..', 'steamuser') or '/' in user:
        return
    users = directory(directory(prefix / 'drive_c', True) / 'users', True)
    unix, steam = users / user, users / 'steamuser'
    if os.path.lexists(unix):
        if not unix.is_symlink() and unix.is_dir() and not os.path.lexists(steam):
            steam.symlink_to(user)
    elif steam.is_dir() and not steam.is_symlink():
        unix.symlink_to('steamuser')


def check_paths(prefix):
    drive = prefix / 'drive_c'
    windows = drive / 'windows'
    for path in (drive, windows, drive / 'users', *(windows / name for name in SYSTEM_DIRS)):
        if os.path.lexists(path):
            directory(path)
    registry = prefix / 'system.reg'
    if os.path.lexists(registry) and (registry.is_symlink() or not registry.is_file()):
        raise ValueError('invalid system.reg')


def components(root):
    path = root / 'wine-components.json'
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError(f'not a Wine runner metadata file: {path}')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('invalid Wine runner metadata')
    for key in ('runner', 'wine', 'family', 'dxvk', 'vkd3d-proton'):
        if not isinstance(data.get(key), str):
            raise ValueError(f'missing or invalid Wine runner field: {key}')
    family = {'vanilla': 'Vanilla', 'tkg': 'TKG'}.get(data['family'])
    version = re.fullmatch(r'(\d+)\.(\d+)[\w.-]*', data['wine'])
    if (not family or not version or data['runner'] != f"Wine-{family}-{data['wine']}-UMU"
            or not isinstance(data.get('vkd3d_enabled', True), bool)):
        raise ValueError('invalid Wine runner identity')
    for key in ('dxvk', 'vkd3d-proton'):
        if not re.fullmatch(r'v?\d+(?:\.\d+)+[a-z]?', data[key]):
            raise ValueError(f'invalid graphics version: {key}')
    wine_version = tuple(map(int, version.groups()))
    use_vkd3d = (data.get('vkd3d_enabled', True) and wine_version >= (7, 1)
                 and not data['dxvk'].lstrip('v').startswith('1.'))
    log(f"runner={data['runner']} dxvk={data['dxvk']} vkd3d-proton={data['vkd3d-proton']}")
    if not use_vkd3d:
        log('VKD3D-Proton disabled for legacy Wine/DXVK')
    return use_vkd3d


def graphics_plan(root, prefix, use_vkd3d):
    """Validate all targets and architectures before touching existing DLLs."""
    with (prefix / 'system.reg').open('rb') as reg:
        win32 = b'#arch=win32' in reg.read(1024).splitlines()
    layouts = [('system32', 'x32' if win32 else 'x64')]
    if not win32 and (prefix / 'drive_c/windows/syswow64').is_dir():
        layouts.append(('syswow64', 'x32'))
    for dirname, abi in layouts:
        folder = system_path(prefix, dirname)
        names = {}
        for file in folder.iterdir():
            key = file.name.lower()
            if key in DLLS:
                if key in names or (not file.is_symlink() and not file.is_file()):
                    raise ValueError(f'ambiguous or invalid graphics DLL: {file}')
                names[key] = file.name
        for provider, modules in COMPONENTS.items():
            if provider == 'vkd3d-proton' and not use_vkd3d:
                continue
            for module in modules:
                filename = module + '.dll'
                src = root / 'graphics' / provider / abi / filename
                if module in ('d3d8', 'd3d10core') and not os.path.lexists(src):
                    continue
                if not src.is_file() or src.resolve() != src or not src.stat().st_size:
                    raise ValueError(f'missing or redirected {abi} graphics DLL: {src}')
                yield src, folder / names.get(filename, filename)


def attach(prefix, plan):
    # Two fixed-name entries per DLL suffice for recovery. The link in the
    # prefix always targets the private marker, never a path from a journal.
    # A crash before or after either rename can be recovered idempotently.
    state = prefix / JOURNAL
    state.mkdir(mode=0o700)
    for src, dest in plan:
        name = f'{dest.parent.name}.{dest.name}'
        marker = state / name
        marker.symlink_to(src)
        if os.path.lexists(dest):
            os.replace(dest, state / (name + '.original'))
        dest.symlink_to(os.path.relpath(marker, dest.parent))


def restore(prefix):
    state = prefix / JOURNAL
    if not os.path.lexists(state):
        return
    directory(state)
    entries = {}
    for item in state.iterdir():
        name = item.name
        if name.endswith('.original'):
            name = name[:-len('.original')]
        subdir, _, dll = name.partition('.')
        if subdir not in SYSTEM_DIRS or dll.lower() not in DLLS:
            raise ValueError(f'unknown graphics journal entry: {item}')
        entries[name] = system_path(prefix, subdir) / dll
    preserved = None
    for name, dest in entries.items():
        marker = state / name
        original = state / (name + '.original')
        if not marker.is_symlink():
            raise ValueError(f'invalid graphics journal marker: {marker}')
        owned = dest.is_symlink() and os.readlink(dest) == os.path.relpath(marker, dest.parent)
        if os.path.lexists(original):
            if not original.is_symlink() and not original.is_file():
                raise ValueError(f'invalid graphics backup: {original}')
            if owned or not os.path.lexists(dest):
                os.replace(original, dest)
            else:
                # A program wrote a new DLL. Preserve both versions.
                if preserved is None:
                    preserved = prefix / ('.umu-preserved-' + uuid.uuid4().hex)
                    preserved.mkdir(mode=0o700)
                os.replace(original, preserved / name)
                log(f'game edited {dest}, original saved in {preserved}')
        elif owned:
            dest.unlink()
        marker.unlink()
    state.rmdir()
    log(f'graphics restored ({len(entries)} entries)')


def overrides(value, modules):
    existing = set()
    for entry in value.split(';'):
        names, sep, _ = entry.partition('=')
        if sep:
            for name in names.split(','):
                name = name.strip().lstrip('*').lower()
                existing.add(name[:-4] if name.endswith('.dll') else name)
    extra = sorted(modules - existing)
    return ';'.join(item for item in (value, ','.join(extra) + '=n,b' if extra else '') if item)


class Wine:
    def __init__(self, root, prefix):
        self.bin = root / 'files/bin'
        self.server = str(self.bin / 'wineserver')
        self.wine = str(self.bin / 'wine')
        self.env = os.environ.copy()
        for key in ('WINELOADER', 'WINEDLLPATH', 'WINEARCH'):
            self.env.pop(key, None)
        self.env.update(WINEPREFIX=str(prefix), WINESERVER=self.server,
                        PATH=str(self.bin) + ':' + self.env.get('PATH', os.defpath))
        # Older amd64 builds can depend on their private libwine.so.
        libs = [str(root / 'files' / name) for name in ('lib64', 'lib')
                if (root / 'files' / name).is_dir()]
        if libs:
            if self.env.get('LD_LIBRARY_PATH'):
                libs.append(self.env['LD_LIBRARY_PATH'])
            self.env['LD_LIBRARY_PATH'] = ':'.join(libs)
        self.cancelled = 0

    def stop(self, sig, _frame):
        self.cancelled = sig

    def wait(self, command):
        process = subprocess.Popen(command, env=self.env)
        stopped = False
        while True:
            try:
                return process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                if self.cancelled and not stopped:
                    stopped = True
                    log(f'stopping Wine after signal {self.cancelled}')
                    subprocess.run([self.server, '-k'], env=self.env, check=False)

    def run(self, args):
        if self.cancelled:
            return 128 + self.cancelled
        # The launcher EXE can exit before the game it spawns. Keep the
        # prefix bound and the DLLs in place until the real server exits.
        rc = self.wait([self.wine, *args])
        status = self.wait([self.server, '-w'])
        if status:
            raise RuntimeError(f'wineserver -w failed ({status})')
        if self.cancelled:
            return 128 + self.cancelled
        return rc if rc >= 0 else 128 - rc


def launch(root, prefix, argv):
    use_vkd3d = components(root)
    log(f'prefix={prefix} cwd={Path.cwd()}')
    check_paths(prefix)
    wine = Wine(root, prefix)
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, wine.stop)
    profile(prefix)
    if not (prefix / 'system.reg').is_file() or not (prefix / 'drive_c/windows/system32').is_dir():
        # Leave existing initialized bottles alone. Stock Wine handles any
        # automatic prefix migration on first use of a different version.
        log('initializing Wine prefix')
        rc = wine.run(['wineboot', '-i'])
        if rc:
            return rc
        check_paths(prefix)
        profile(prefix)
    try:
        if os.environ.get('UMU_WINE_GRAPHICS') != '0':
            plan = list(graphics_plan(root, prefix, use_vkd3d))
            attach(prefix, plan)
            modules = {src.stem for src, _ in plan}
            wine.env['WINEDLLOVERRIDES'] = overrides(wine.env.get('WINEDLLOVERRIDES', ''), modules)
            log(f'graphics active ({len(plan)} DLLs)')
        else:
            log('graphics disabled by UMU_WINE_GRAPHICS=0')
        return wine.run(argv)
    finally:
        restore(prefix)


def main(argv):
    recovery = len(argv) == 2 and argv[0] == '--recover'
    if recovery:
        target = Path(argv[1])
        if target.is_symlink() and (target.name != 'pfx' or not target.samefile(target.parent)):
            raise ValueError(f'redirected recovery target: {target}')
        prefix = target.resolve(strict=True)
        if not os.path.lexists(prefix / JOURNAL):
            return 0
    else:
        if not argv:
            raise ValueError('missing Windows program')
        base = Path(os.environ['STEAM_COMPAT_DATA_PATH'])
        if not base.is_absolute():
            raise ValueError('missing absolute STEAM_COMPAT_DATA_PATH')
        base = base.resolve(strict=True)
        prefix = base / 'pfx'
        if prefix.is_symlink() and prefix.resolve(strict=True) == base:
            prefix = base
        directory(prefix, create=True)
    lock = os.open(prefix, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        restore(prefix)
        return 0 if recovery else launch(ROOT, prefix, argv)
    finally:
        os.close(lock)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        log(f'ERROR: {error}')
        sys.exit(72)
