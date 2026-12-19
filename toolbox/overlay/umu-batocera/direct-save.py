#!/usr/bin/env python3
"""Exclusive, write-through SAVEDIR sessions. Never copy or delete save data."""
import ctypes
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys

SAVES = Path('/userdata/saves/windows')
LOCK = '.umu-direct-save.lock'
FD = 9
TEMP = '.umu-bind-link'
copy = runpy.run_path(str(Path(__file__).with_name('prefix-copy.py')))
directory_fd = copy['directory_fd']


def log(message):
    print(message, file=sys.stderr, flush=True)


def savedir(source, game):
    config = source / 'autorun.cmd'
    if config.is_symlink() or not config.is_file() or config.stat().st_size > 1024 * 1024:
        raise ValueError('missing or unsafe autorun.cmd')
    values = []
    for line in config.read_text(encoding='utf-8-sig', errors='replace').splitlines():
        key, sep, raw = line.partition('=')
        if sep and key.strip().upper() == 'SAVEDIR':
            values.append(raw.strip())
    if len(values) != 1:
        raise ValueError('UMU_DIRECT_SAVE requires exactly one SAVEDIR')
    value = values[0]
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    value = value.replace('\\', '/').removesuffix('/')
    if value.startswith('./'):
        value = value[2:]
    if re.search(r'[:*?"<>|;,\x00-\x1f\ufffd]', value) or len(os.fsencode(value)) > 768:
        raise ValueError('unsafe SAVEDIR')
    parts = value.split('/')
    if (len(parts) < 3 or parts[0] != 'drive_c'
            or any(p in ('', '.', '..') or p.endswith((' ', '.')) or
                   p.casefold().startswith('.umu-') for p in parts)):
        raise ValueError('expected a dedicated subdirectory under drive_c')
    names = [p.casefold() for p in parts]
    if game.casefold() in ('users', 'windows', 'programdata', 'system32', 'syswow64'):
        raise ValueError('invalid game root')
    if parts[1] == game:
        return Path(value), True
    if (names[1] == 'users' and len(parts) >= 5 and
            (names[3] in ('documents', 'my documents', 'saved games')
             or (names[3] == 'appdata' and len(parts) >= 6 and
                 names[4] in ('local', 'locallow', 'roaming')))):
        return Path(value), False
    if names[1] == 'programdata' and len(parts) >= 4:
        return Path(value), False
    raise ValueError('SAVEDIR outside game or dedicated profile directory')


def check_fs(kind, options):
    if 'ro' in options:
        raise ValueError('read-only save destination')
    if kind in ('nfs', 'nfs4'):
        if options & {'nolock', 'local_lock=all', 'local_lock=flock'}:
            raise ValueError('NFS shared file locking disabled')
    elif kind not in {'ext2', 'ext3', 'ext4', 'btrfs', 'xfs', 'f2fs', 'zfs', 'tmpfs',
                      'overlay', 'exfat', 'vfat', 'ntfs3', 'bcachefs'}:
        raise ValueError(f'unsupported save locking filesystem: {kind}')


def filesystem(fd):
    info = Path(f'/proc/self/fdinfo/{fd}').read_text()
    mid = next((line.split()[1] for line in info.splitlines() if line.startswith('mnt_id:')), None)
    for line in Path('/proc/self/mountinfo').read_text(errors='replace').splitlines():
        left, right = line.split(' - ', 1)
        fields = left.split()
        if fields[0] == mid:
            kind, _, options = right.split()[:3]
            check_fs(kind, set(fields[5].split(',')) | set(options.split(',')))
            return kind
    raise ValueError('unknown save mount')


def describe(source, game):
    rel, in_game = savedir(source, game)
    entry = source / rel
    if entry.parent.resolve(strict=True) != entry.parent:
        raise ValueError('redirected SAVEDIR parent')
    for suffix in ('.umu-direct-local', '.umu-direct-link'):
        if os.path.lexists(str(entry) + suffix):
            raise ValueError('pending legacy save recovery')
    backup = Path(str(entry) + TEMP)
    link = entry
    if os.path.lexists(backup):
        if not in_game:
            raise ValueError('unexpected save recovery entry')
        # SIGKILL can leave the link beside an empty or missing mountpoint.
        # Batocera may also have put back an identical link independently.
        if not backup.is_symlink():
            raise ValueError('invalid save recovery link')
        if entry.is_symlink():
            if entry.resolve(strict=True) != backup.resolve(strict=True):
                raise ValueError('conflicting save redirects')
        elif os.path.lexists(entry) and (not entry.is_dir() or any(entry.iterdir())):
            raise ValueError('nonempty interrupted save bind, keeping both entries')
        link = backup
    dest = link.resolve(strict=True)
    if not dest.is_dir():
        raise ValueError('save target is not a directory')
    if link.is_symlink():
        if SAVES not in dest.parents:
            raise ValueError('save link outside Batocera saves/windows')
    elif dest != entry:
        raise ValueError('redirected save directory')
    # A non-recursive bind must never silently hide a nested filesystem.
    if copy['mounted_below'](dest):
        raise ValueError('nested save mounts are not supported')
    with directory_fd(dest) as folder:
        kind = filesystem(folder)
        if not os.access('.', os.W_OK | os.X_OK, dir_fd=folder):
            raise ValueError('save directory is not writable')
    return dict(rel=str(rel), game=in_game, link=link.is_symlink(),
                dest=str(dest) if link.is_symlink() else '', fs=kind)


def target(source, plan):
    return Path(plan['dest']) if plan['link'] else source / plan['rel']


def check_lock(fd, directory):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            not os.path.samestat(info, os.stat(LOCK, dir_fd=directory, follow_symlinks=False))):
        raise ValueError('unsafe or replaced save lock')
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise ValueError('direct_save_busy=1') from exc
    if not os.path.samestat(info, os.stat(LOCK, dir_fd=directory, follow_symlinks=False)):
        raise ValueError('lock changed during acquisition')


def verify(source, game, plan):
    if describe(source, game) != plan:
        raise ValueError('SAVEDIR changed while preparing launch')
    with directory_fd(target(source, plan)) as folder:
        check_lock(FD, folder)


def lock_and_exec(prefix, exe, wrapper, *args):
    source = Path(prefix).resolve(strict=True)
    parts = Path(exe).relative_to(source / 'drive_c').parts
    if len(parts) < 2 or '..' in parts or source.suffix.lower() not in ('.wine', '.wsquashfs', '.wtgz'):
        raise ValueError('UMU_DIRECT_SAVE requires a split prefix')
    plan = describe(source, parts[0])
    directory = target(source, plan)
    with directory_fd(directory) as folder:
        # A persistent inode is essential: unlinking a locked file lets a second
        # client lock a new inode. No PID expiry or stale-lock deletion.
        if filesystem(folder) != plan['fs']:
            raise ValueError('save mount changed before lock acquisition')
        fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o666, dir_fd=folder)
        check_lock(fd, folder)
    if fd != FD:
        os.dup2(fd, FD)
        os.close(fd)
    os.set_inheritable(FD, True)
    log(f'direct_save_locked={directory} fs={plan["fs"]}')
    os.environ['_UMU_LOCKED_SAVE'] = json.dumps(plan, separators=(',', ':'))
    os.dup2(7, 2)  # Original stderr, saved by the shell before lock acquisition.
    os.close(7)
    os.execv(wrapper, [wrapper, *args])


def move_link(parent, src, dst):
    # OverlayFS can reject RENAME_EXCHANGE between a directory and a link.
    # Only ever rename the link, and never replace an existing entry.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(parent, os.fsencode(src.name), parent, os.fsencode(dst.name), 1):
        raise OSError(ctypes.get_errno(), 'SAVEDIR rename without replacement')


def game_link(source, plan, restore=False):
    """Only game-side links need a mountpoint in the external game tree."""
    if not (plan['game'] and plan['link']):
        return
    entry = source / plan['rel']
    backup = Path(str(entry) + TEMP)
    dest = Path(plan['dest'])
    with directory_fd(entry.parent) as parent:
        if entry.is_symlink():
            if entry.resolve(strict=True) != dest:
                raise ValueError('game save redirect changed')
            if os.path.lexists(backup):
                if not backup.is_symlink() or backup.resolve(strict=True) != dest:
                    raise ValueError('conflicting save redirects')
                os.unlink(backup.name, dir_fd=parent)
            if restore:
                return
            move_link(parent, entry, backup)
        if not backup.is_symlink() or backup.resolve(strict=True) != dest:
            raise ValueError('lost game save redirect')
        if os.path.lexists(entry):
            if entry.is_symlink() or not entry.is_dir() or any(entry.iterdir()):
                raise ValueError('save placeholder changed, preserving both entries')
            if restore:
                os.rmdir(entry.name, dir_fd=parent)
        if restore:
            move_link(parent, backup, entry)
            log(f'direct_save_link_restored={entry}')
        elif not os.path.lexists(entry):
            os.mkdir(entry.name, mode=0o700, dir_fd=parent)


if __name__ == '__main__':
    try:
        if sys.argv[1] == 'restore':
            source, game, payload = sys.argv[2:]
            plan = json.loads(payload)
            verify(Path(source), game, plan)
            game_link(Path(source), plan, restore=True)
        else:
            lock_and_exec(*sys.argv[1:])
    except (OSError, ValueError, RuntimeError, KeyError, AttributeError) as exc:
        log(f'direct_save_refused={exc}')
        if 'direct_save_busy=1' in str(exc):
            message = 'UMU - Sauvegardes deja utilisees / Saves already in use'
        else:
            message = 'UMU - SAVEDIR indisponible / Direct save unavailable'
        try:
            subprocess.run(['curl', '-fsS', '--max-time', '2', '-H', 'Content-Type: text/plain',
                            '--data-binary', message, 'http://127.0.0.1:1234/notify'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        sys.exit(95)
