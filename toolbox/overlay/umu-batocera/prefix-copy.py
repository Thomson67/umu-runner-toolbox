#!/usr/bin/env python3
"""Materialize a split prefix, then expose its opted-in caches and saves only to the game."""
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import shutil
import subprocess
import sys
import uuid
from contextlib import contextmanager, ExitStack
from functools import lru_cache

HERE = Path(__file__).resolve().parent
TOOLBOX = Path('/userdata/system/umu/toolbox')
RESERVE_KIB = 256 * 1024
MAX_PATHS = 32


def log(message):
    print(message, file=sys.stderr, flush=True)


def overlaps(a, b):
    return a == b or a in b.parents or b in a.parents


def cache_name(raw):
    """Only explicit cache/temp subdirectories. Never treat a glob as a path."""
    value = raw.strip().strip('"')
    if value.startswith('./'):
        value = value[2:]
    if not value or len(os.fsencode(value)) > 768 or re.search(r'[\\:*?"<>|\x00-\x1f]', value):
        raise ValueError('invalid characters')
    parts = value.split('/')
    if parts[0].lower() == 'drive_c':
        parts.pop(0)
    if any(p in ('', '.', '..') or p.endswith((' ', '.')) or p.startswith('.umu-') for p in parts):
        raise ValueError('invalid component')
    lower = [s.casefold() for s in parts]
    if not ((len(parts) >= 5 and lower[0] == 'users' and lower[2] == 'appdata'
             and lower[3] in ('local', 'locallow', 'roaming'))
            or (len(parts) >= 3 and lower[0] == 'programdata')):
        raise ValueError('outside AppData or application ProgramData')
    if (any(s in {'saves', 'save', 'saved games', 'savegames', 'savedgames', 'savegame',
                  'documents', 'system32', 'windows'} for s in lower)
            or not (lower[-1] in ('temp', 'tmp') or lower[-1].endswith(('cache', 'caches')))):
        raise ValueError('not a dedicated cache directory')
    return Path('drive_c', *parts)


def mounted_below(root):
    paths = set()
    for line in Path('/proc/self/mountinfo').read_bytes().splitlines():
        target = Path(os.fsdecode(re.sub(rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]),
                                         line.split()[4])))
        if root in target.parents:
            paths.add(target.relative_to(root))
    return paths


def plain_dir(path):
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError(f'missing or redirected directory: {path}')


def discover(source, game, backup='', artitux=False, compressed=False, direct=False):
    config = source / 'autorun.cmd'
    if config.is_symlink() or not config.is_file() or config.stat().st_size > 1024 * 1024:
        return []
    requests, saves = [], []
    for line in config.read_text(encoding='utf-8-sig', errors='replace').splitlines():
        key, sep, value = line.partition('=')
        if not sep or not value.strip():
            continue
        key = key.strip().upper()
        if key in ('CACHEDIR', 'CACHEDIRS'):
            requests.extend(p.strip() for p in re.split('[;,]', value) if p.strip())
        elif key == 'SAVEDIR':
            for item in re.split('[;,]', value):
                item = item.strip().strip('"').replace('\\', '/').rstrip('/')
                if not item:
                    continue
                if item[:3].lower() == 'c:/':
                    item = 'drive_c/' + item[3:]
                original = Path(item)
                if (original.parts[:2] == ('drive_c', game) and '..' not in original.parts
                        and not direct and os.path.lexists(str(source / original) + '.umu-bind-link')):
                    raise ValueError('interrupted game-side save bind: resume with UMU_DIRECT_SAVE=1')
                rel = Path(item.casefold())
                if rel.parts[:1] != ('drive_c',):
                    rel = Path('drive_c') / rel
                saves.append(rel)
                try:
                    dest = (source / item).resolve()
                    if source in dest.parents:
                        saves.append(Path(str(dest.relative_to(source)).casefold()))
                except (RuntimeError, OSError):
                    saves.append(Path('drive_c'))
    if not requests:
        return []
    if len(requests) > 128 or (artitux and compressed and saves and not direct):
        # The Artitux supervisor can select a separate persistent private prefix.
        log('cachedir_fallback=private-prefix-or-too-many-entries')
        return []
    mounts = mounted_below(source)
    chosen = set()
    for raw in requests:
        try:
            path = cache_name(raw)
            folded = Path(str(path).casefold())
            if (path.parts[1].casefold() in (game.casefold(), backup.casefold())
                    or any(overlaps(folded, save) for save in saves)
                    or any(overlaps(path, m) for m in mounts)):
                raise ValueError('overlaps game, save, backup or mount')
            plain_dir(source / path)
            if os.statvfs(source / path).f_flag & os.ST_RDONLY:
                raise ValueError('read-only filesystem')
            if artitux:
                # Do not chown persistent cache data to grant access to the game.
                account = pwd.getpwnam('nobody')
                if subprocess.run(['test', '-w', str(source / path)], user=account.pw_uid,
                                  group=account.pw_gid, extra_groups=[]).returncode:
                    raise ValueError('cache not writable by the game account')
            chosen.add(path)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            log(f'cachedir_ignored={raw!r} reason={error}')
    if len(chosen) > MAX_PATHS or any(a in b.parents for a in chosen for b in chosen):
        log('cachedir_fallback=overlapping-or-too-many-directories')
        return []
    return sorted(chosen)


def private_namespace():
    # Mounts belong to the exec'd game process tree. Even SIGKILL cannot leave
    # submounts behind on the host's adapter or on the materialized prefix.
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.unshare(0x00020000):  # CLONE_NEWNS
        raise OSError(ctypes.get_errno(), 'unshare(CLONE_NEWNS)')
    if libc.mount(None, b'/', None, 0x4000 | 0x40000, None):  # MS_REC | MS_PRIVATE
        raise OSError(ctypes.get_errno(), 'make-rprivate')
    return libc


@contextmanager
def directory_fd(path):
    # Pin every component without following links. Use the resulting descriptor
    # for mount(2) itself, not just for a check before a second path lookup.
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('unsafe mount path')
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_RDONLY
    fd = os.open('/', flags)
    try:
        for component in path.parts[1:]:
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def bind(libc, src, dst, save=None):
    import ctypes
    with directory_fd(src) as origin, directory_fd(dst) as target:
        if save:
            save['check_lock'](save['FD'], origin)
        if not (save and os.path.samestat(os.fstat(origin), os.fstat(target))) and os.listdir(target):
            raise ValueError(f'nonempty mount target: {dst}')
        if libc.mount(f'/proc/self/fd/{origin}'.encode(), f'/proc/self/fd/{target}'.encode(),
                      None, 4096, None):  # MS_BIND
            raise OSError(ctypes.get_errno(), f'bind {src} -> {dst}')
        if not os.path.samestat(os.fstat(origin), dst.stat()):
            raise ValueError(f'mount verification failed: {dst}')
        if save:
            # Pin the lock entry in each game view. Folder cleanups by the
            # application must not unlink the inode held by another client.
            # Reopen in this namespace: fd 9 references the parent's mount.
            with directory_fd(dst) as root:
                pin = os.open(save['LOCK'], os.O_PATH | os.O_NOFOLLOW, dir_fd=root)
                try:
                    if not os.path.samestat(os.fstat(save['FD']), os.fstat(pin)):
                        raise ValueError('replaced direct save lock')
                    lockfile = f'/proc/self/fd/{pin}'.encode()
                    if libc.mount(lockfile, lockfile, None, 4096, None):
                        raise OSError(ctypes.get_errno(), 'protect direct save lock')
                finally:
                    os.close(pin)
    log(f'{"save" if save else "cache"}_session_bind={dst} source={src}')


def direct_api():
    return runpy.run_path(str(HERE / 'direct-save.py'))


def run_guarded(libc, command):
    # Keep both locks while UMU waits for Wine, including orphaned children.
    import ctypes
    import signal
    if libc.prctl(36, 1, 0, 0, 0):  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), 'cannot supervise direct save session')
    child = subprocess.Popen(command, close_fds=False)
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda number, frame: child.send_signal(number))
    result = child.wait()
    while True:
        try:
            os.wait()
        except ChildProcessError:
            break
    sys.exit(result if result >= 0 else 128 - result)


def launch(source, runtime, pfx, plan, artitux, game, game_source, view, cwd, *command):
    source, runtime, pfx = map(Path, (source, runtime, pfx))
    if not pfx.samefile(runtime) or not command:
        raise ValueError('incorrect Proton adapter or missing command')
    libc = private_namespace()
    # Artitux validates an unmounted seed and recursively binds only the adapter.
    targets = [pfx] if artitux == '1' else [runtime, pfx]
    mounts = {root: mounted_below(root) for root in [source, *targets]}
    plan = json.loads(plan)
    save = plan.get('save') if isinstance(plan, dict) else None
    if save:
        api = direct_api()
        api['verify'](source, Path(game_source).name, save)
    for item in plan['caches'] if save else plan:
        rel = cache_name(item)
        if any(overlaps(rel, m) for values in mounts.values() for m in values):
            raise ValueError(f'unexpected mount at {rel}')
        for root in targets:
            bind(libc, source / rel, root / rel)
        log(f'cache_bound={rel}')
    if game_source != view:
        target = Path(view)
        if Path(target.name) in mounted_below(target.parent):
            raise ValueError(f'game view already mounted: {target}')
        bind(libc, Path(game_source), target)
    if game:
        if game in ('.', '..') or '/' in game:
            raise ValueError('unsafe game directory')
        bind(libc, Path(view), pfx / 'drive_c' / game)
    if save:
        rel = Path(save['rel'])
        dest = api['target'](source, save)
        if save['game']:
            api['game_link'](source, save)
            suffix = Path(*rel.parts[2:])
            locations = [Path(game_source) / suffix]
            if view != game_source:
                locations.append(Path(view) / suffix)
            if game:
                locations.append(pfx / rel)
        else:
            if any(overlaps(rel, m) for root in targets for m in mounts[root]):
                raise ValueError(f'unexpected save mount at {rel}')
            locations = [root / rel for root in targets]
        # Also protect the lock when another native link reaches the hub.
        if save['link']:
            locations.append(dest)
        for location in locations:
            bind(libc, dest, location, api)
        if artitux == '1':
            account = pwd.getpwnam('nobody')
            for perm in ('-w', '-x'):
                subprocess.run(['test', perm, str(dest)], user=account.pw_uid,
                               group=account.pw_gid, extra_groups=[], check=True)
        log(f'direct_save_bound={rel} source={dest}')
    os.chdir(cwd)
    os.environ['PWD'] = os.getcwd()
    if save:
        run_guarded(libc, command)
    os.execvp(command[0], command)


@contextmanager
def progress():
    """A private nonblocking pipe. Display failures never fail a prefix copy."""
    child = None
    previous = -1
    try:
        config = TOOLBOX / 'config/splash-mode'
        mode = config.read_text().strip() if config.is_file() else 'auto'
        if mode not in ('always', 'off'):
            mode = 'auto'
        if mode != 'off' and (HERE / 'umu-splash.py').is_file():
            child = subprocess.Popen([sys.executable, '-I', HERE / 'umu-splash.py', mode],
                                     stdin=subprocess.PIPE, stdout=sys.stderr, bufsize=0)
            os.set_blocking(child.stdin.fileno(), False)
    except (OSError, UnicodeError, subprocess.SubprocessError) as error:
        log(f'splash_unavailable={error}')

    def send(value):
        nonlocal previous
        if child is None or value <= previous:
            return
        try:
            if child.stdin.write(bytes([value])):
                previous = value
        except OSError:
            pass

    try:
        yield send
    finally:
        if child is not None:
            child.stdin.close()
            try:
                child.wait(timeout=0.55)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def batches(source, game, backup, caches):
    """Partition only ancestors of caches. cp -a handles every intact subtree."""
    directories = []
    groups = []
    excluded = {Path('drive_c', game)}
    if backup:
        excluded.add(Path('drive_c', backup))

    def visit(relative):
        directories.append(relative)
        group = []
        for item in (source / relative).iterdir():
            rel = relative / item.name
            if (rel in excluded or rel in caches or item.name.startswith('.umu-prefix-sync-')
                    or rel == Path('.umu-cache-binds.list')):
                continue
            if rel == Path('drive_c') or any(rel in cache.parents for cache in caches):
                plain_dir(item)
                visit(rel)
            else:
                group.append(item)
        # Keep argv short and report individual large subtrees as they finish.
        for start in range(0, len(group), 128):
            groups.append((relative, group[start:start + 128]))

    visit(Path('.'))
    return directories, groups


def size_kib(paths):
    if not paths:
        return 0
    # The total handles hardlinks and names with embedded line breaks.
    data = subprocess.check_output(['du', '-skc', '--', *paths])
    return int(data.splitlines()[-1].split(None, 1)[0])


@lru_cache(maxsize=1)
def module_rules():
    return runpy.run_path(str(HERE / 'prefix-isolation.py'))


def relative_module(link, raw, runners):
    """Interpret a relative PE link at its original location, before relocation."""
    if not raw.startswith('../'):
        return None
    # Only a plain climb followed by the path into the runner tree. Never
    # resolve arbitrary save links, junctions or symlinked ancestors.
    parts = Path(raw).parts
    parent = link.parent
    while parts and parts[0] == '..':
        parent = parent.parent
        parts = parts[1:]
    if '..' in parts:
        return None
    target = parent.joinpath(*parts)
    if not target.is_relative_to(runners):
        return None
    layout = target.relative_to(runners).parts
    rules = module_rules()
    if not rules['module_layout'](layout, target.name):
        windows = next((p for p in link.parents if p.name == 'windows' and p.parent.name == 'drive_c'), None)
        if not windows or not rules['optional_resource'](link.relative_to(windows), target, runners):
            return None
    check = runners
    for part in layout:
        check = check / part
        if check.is_symlink():
            return None
    if target.name.casefold() != link.name.casefold():
        windows = next((p for p in link.parents if p.name == 'windows' and p.parent.name == 'drive_c'), None)
        if not windows or not rules['declared'](link.relative_to(windows), runners / layout[0], target):
            return None
    return target


def rebase_windows_links(source, runtime, original, runners):
    """cp -a preserved the spelling of links, but the prefix depth changed."""
    windows = runtime / 'drive_c/windows'
    if windows.is_symlink() or not windows.is_dir():
        return
    stack = [windows]
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                elif entry.is_symlink():
                    copied = Path(entry.path)
                    raw = os.readlink(copied)
                    if not raw.startswith('../'):
                        continue
                    rel = copied.relative_to(runtime)
                    target = relative_module(original / rel, raw, runners)
                    if target is None and source != original:
                        target = relative_module(source / rel, raw, runners)
                    if target is None:
                        continue
                    tmp = copied.with_name('.umu-rebase-' + uuid.uuid4().hex)
                    tmp.symlink_to(target)
                    try:
                        os.replace(tmp, copied)
                    finally:
                        tmp.unlink(missing_ok=True)


def copy_prefix(source, runtime, game, backup, caches, send, save=None, *, canonical_source=None):
    plain_dir(source / 'drive_c')
    plain_dir(runtime / 'drive_c')
    skipped = caches + ([Path(save['rel'])] if save and not save['game'] else [])
    dirs, groups = batches(source, game, backup, skipped)
    saved = size_kib([source / rel for rel in caches])
    # Measure each partition once. There is no recursive polling of the prefix.
    work = [(rel, files, size_kib(files)) for rel, files in groups]
    total = sum(size for _, _, size in work)
    needed = total + 4 * (len(dirs) + len(skipped))
    available = shutil.disk_usage(runtime).free // 1024
    log(f'runtime_space_cache_excluded_kib={saved} ({saved / 1024:.1f} MiB)')
    log(f'runtime_space_needed_kib={needed} available_kib={available} reserve_kib={RESERVE_KIB}')
    if not work or available < needed + RESERVE_KIB:
        raise ValueError('insufficient free space or empty prefix')
    for rel in dirs[1:] + skipped:
        (runtime / rel).mkdir(exist_ok=(rel == Path('drive_c')))
    done = 0
    send(0)
    for rel, files, size in work:
        with subprocess.Popen(['cp', '-a', '--', *files, runtime / rel], stdout=subprocess.DEVNULL,
                              close_fds=False) as proc:
            while True:
                try:
                    if proc.wait(timeout=0.2):
                        raise subprocess.CalledProcessError(proc.returncode, proc.args)
                    break
                except subprocess.TimeoutExpired:
                    # cp may use reflinks or kernel copies. Progress is an estimate,
                    # bounded by the current batch, 100 only after success.
                    try:
                        io = Path(f'/proc/{proc.pid}/io').read_text()
                        copied = int(re.search(r'^wchar: (\d+)', io, re.M)[1]) // 1024
                        send(min(99, (done + min(size, copied)) * 100 // max(total, 1)))
                    except (OSError, ValueError, TypeError):
                        pass
        done += size
        send(min(99, done * 100 // max(total, 1)))
    rebase_windows_links(source, runtime, canonical_source or source, HERE.parent.parent)
    for rel in reversed(dirs):
        if rel in (Path('.'), Path('drive_c')):
            continue
        info = (source / rel).stat()
        if os.geteuid() == 0:
            os.chown(runtime / rel, info.st_uid, info.st_gid)
        shutil.copystat(source / rel, runtime / rel)
    send(100)


def prepare(source, runtime, pid, backup, artitux, reuse, locked=''):
    source, runtime = Path(source), Path(runtime)
    api = runpy.run_path(str(HERE / 'runtime-prefix.py'))
    store = api['PrefixStore']()
    data = store.read(store.path(runtime))
    token = api['process_token'](int(pid))
    if (not token or data['pid'] != int(pid) or data['process_token'] != token
            or data['phase'] != ('running' if reuse == '1' else 'preparing')):
        raise ValueError('session owner or phase changed')
    game = data['game_dir']
    save = json.loads(locked) if locked else None
    if locked:
        if not isinstance(save, dict) or not save:
            raise ValueError('missing direct save plan')
        direct_api()['verify'](source, game, save)
    with ExitStack() as stack:
        send = stack.enter_context(progress()) if reuse != '1' else None
        caches = discover(source, game, backup, artitux == '1', source != Path(data['source']),
                          direct=bool(save))
        if save:
            private_namespace()  # A requested direct save must never silently become a copy.
            folded = Path(save['rel'].casefold())
            if any(overlaps(folded, Path(str(cache).casefold())) for cache in caches):
                raise ValueError('cache overlaps direct save')
        elif caches:
            try:
                private_namespace()  # Probe before excluding a single byte.
            except (OSError, ImportError, AttributeError) as error:
                log(f'cachedir_fallback=private-mounts-unavailable {error}')
                caches = []
        paths = [str(p) for p in caches]
        log(f'cachedir_from_autorun={int(bool(paths))} count={len(paths)}')
        if reuse == '1':
            if data.get('cache_dirs', []) != paths:
                raise ValueError('cache plan changed during recovery')
            if data.get('save_bind') != save:
                raise ValueError('direct save plan changed during recovery')
            if paths or save:
                # An interrupted private C: bind leaves only its empty placeholder.
                stale = runtime / 'drive_c' / game
                if stale.exists():
                    plain_dir(stale)
                    stale.rmdir()
        else:
            data['cache_dirs'] = paths
            if save:
                data['save_bind'] = save
            store.write(runtime, data)
            copy_prefix(source, runtime, game, backup, caches, send, save,
                        canonical_source=Path(data['source']))
    plan = dict(caches=paths, save=save) if save else paths
    print(json.dumps(plan, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        {'prepare': prepare, 'launch': launch}[sys.argv[1]](*sys.argv[2:])
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f'prefix-copy failed: {exc}')
