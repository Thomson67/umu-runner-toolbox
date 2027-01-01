#!/usr/bin/env python3
"""Detach Windows files pointing into runners without traversing save links."""
import argparse
import fcntl
import filecmp
from functools import lru_cache
import hashlib
import json
import uuid
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def pe_machine(path):
    """Read the PE architecture before using a different runner's replacement."""
    with path.open('rb') as source:
        header = source.read(64)
        if len(header) != 64 or header[:2] != b'MZ':
            return None
        offset = int.from_bytes(header[60:64], 'little')
        if offset < 64 or offset > 16 * 1024 * 1024:
            return None
        source.seek(offset)
        pe = source.read(6)
        return int.from_bytes(pe[4:6], 'little') if pe[:4] == b'PE\0\0' and len(pe) == 6 else None


def library_dirs(arch):
    return ('lib', 'lib64') if arch == 'x86_64-windows' else ('lib',)


def retired_winegstreamer(path, windows, selected_runner, arch, expected):
    """Check that the selected distribution deliberately retired this DLL."""
    directory = 'system32' if arch == 'x86_64-windows' else 'syswow64'
    if template_relative(path.relative_to(windows), arch) != Path(directory) / 'winegstreamer.dll':
        return False
    bases = (selected_runner / 'files', selected_runner, selected_runner / 'dist')
    # Never treat broken, redirected or incompatible replacements as absent.
    for base in bases:
        default = base / 'share/default_pfx/drive_c/windows' / directory
        if os.path.lexists(default / path.name):
            return False
        for lib in library_dirs(arch):
            if os.path.lexists(base / lib / 'wine' / arch / path.name):
                return False
    for base in bases:
        default = base / 'share/default_pfx/drive_c/windows' / directory / 'winedmo.dll'
        for lib in library_dirs(arch):
            module = base / lib / 'wine' / arch / default.name
            if (module.is_file() and module.resolve() == module and
                    default.resolve() == module and pe_machine(module) == expected):
                return True
    return False


PROTON_PE_GROUPS = ('dxvk', 'vkd3d', 'vkd3d-proton', 'nvapi', 'icu')
ICU_MODULES = ('icuin68.dll', 'icuuc68.dll', 'icudt68.dll')
MACHINE = {'x86_64-windows': 0x8664, 'i386-windows': 0x14c}


def module_layout(parts, name):
    """Recognize Wine PE libraries and Proton's per-ABI module directories."""
    layout = parts[1:]
    if (len(layout) == 4 and layout[0] == 'graphics'
            and parts[0].startswith(('Wine-Vanilla-', 'Wine-TKG-')) and parts[0].endswith('-UMU')
            and layout[1] in ('dxvk', 'vkd3d-proton') and layout[2] in ('x32', 'x64')
            and layout[3].casefold() == name.casefold() and name.lower().endswith('.dll')):
        arch = 'x86_64-windows' if layout[2] == 'x64' else 'i386-windows'
        return 'lib', 'wine', layout[1], arch, layout[3]
    if layout[:1] in (('files',), ('dist',)):
        layout = layout[1:]
    # GE 9 stored its ICU links outside wine/. Normalize the provider index
    # without extending recognition to arbitrary DLLs under lib or lib64.
    if (len(layout) == 3 and layout[0] in ('lib', 'lib64') and layout[1] == 'icu'
            and layout[2].casefold() == name.casefold() and name.casefold() in ICU_MODULES):
        return layout[0], 'wine', 'icu', layout[2]
    if (len(layout) not in (4, 5) or layout[1] != 'wine'
            or layout[-1].casefold() != name.casefold()):
        return None
    if len(layout) == 4 and layout[2] in MACHINE and layout[0] in library_dirs(layout[2]):
        return layout
    if layout[2] not in PROTON_PE_GROUPS or not name.lower().endswith('.dll'):
        return None
    if layout[2] == 'icu' and (len(layout) != 5 or name.casefold() not in ICU_MODULES):
        return None
    if len(layout) == 5:
        return layout if layout[3] in MACHINE and layout[0] in library_dirs(layout[3]) else None
    if layout[0] in ('lib', 'lib64'):
        return layout
    return None


def module_arch(layout):
    if layout[-2] in MACHINE:
        return layout[-2]
    return 'x86_64-windows' if layout[0] == 'lib64' else 'i386-windows'


def provider_candidates(base, arch, group, name):
    # Recent Proton uses lib/wine/<group>/<arch>/ for both ABIs. Older
    # releases select the ABI through lib/ or lib64/ without an arch folder.
    if group == 'icu' and name.casefold() not in ICU_MODULES:
        return
    if (base.name.startswith(('Wine-Vanilla-', 'Wine-TKG-')) and base.name.endswith('-UMU')
            and (base / 'wine-components.json').is_file() and group in ('dxvk', 'vkd3d', 'vkd3d-proton')):
        provider = 'vkd3d-proton' if group == 'vkd3d' else group
        abi = 'x64' if arch == 'x86_64-windows' else 'x32'
        yield base / 'graphics' / provider / abi / name.lower()
    for lib in library_dirs(arch):
        yield base / lib / 'wine' / group / arch / name
    legacy = 'lib64' if arch == 'x86_64-windows' else 'lib'
    if group == 'icu':
        yield base / legacy / group / name
    else:
        yield base / legacy / 'wine' / group / name


def roots(runner):
    return runner / 'files', runner, runner / 'dist'


def declared(relative, runner, origin):
    """Require the distribution itself to declare this exact mapping."""
    if not origin.is_file():
        return False
    for base in roots(runner):
        template = base / 'share/default_pfx/drive_c/windows' / relative
        if (template.is_symlink() and template.parent.resolve() == template.parent
                and template.resolve() == origin):
            return True
    return False


def spool_arch(relative):
    """Wine installs both print environments under System32, even in WoW64."""
    parent = tuple(p.casefold() for p in relative.parent.parts)
    if parent[:2] != ('system32', 'spool'):
        return None
    if not ((len(parent) == 4 and parent[2] == 'prtprocs')
            or (len(parent) == 5 and parent[2] == 'drivers' and parent[4] == '3')):
        return None
    return {'w32x86': 'i386-windows', 'x64': 'x86_64-windows'}.get(parent[3])


def system_module(relative, arch, runner, origin):
    """Accept unusual subdirectories, aliases and extensions only by template."""
    if origin.name.casefold() != relative.name.casefold():
        return declared(relative, runner, origin)
    parent = tuple(p.casefold() for p in relative.parent.parts)
    if parent[:1] == ('microsoft.net',):
        framework = 'framework64' if arch == 'x86_64-windows' else 'framework'
        return (len(parent) == 3 and parent[1] == framework
                and re.fullmatch(r'v[0-9]+(?:\.[0-9]+){1,3}', parent[2]) is not None
                and relative.suffix.casefold() in ('.dll', '.exe'))
    if parent[:1] in (('system32',), ('syswow64',)):
        ext = relative.suffix.casefold()
        # These three mappings are installed by Wine's own wine.inf. An
        # archive can reference them after the original runner was removed.
        if spool_arch(relative) == arch:
            name = relative.name.casefold()
            if name == 'wineps.drv' or (parent[2] == 'prtprocs' and name == 'winprint.dll'):
                return True
        if len(parent) == 1 and ext in {'.dll', '.drv', '.exe', '.sys', '.ax', '.cpl', '.acm', '.ocx'}:
            return True
        if parent[1:] == ('drivers',) and ext == '.sys':
            return True
        if (len(parent) == 4 and parent[1:3] == ('driverstore', 'filerepository')
                and '.inf_' in parent[3] and ext in ('.dll', '.sys')):
            return True
    return declared(relative, runner, origin)


@lru_cache(maxsize=8)
def system32_arch(windows):
    # Pure Win32 has no WoW64 split. Never infer it from missing directories
    # in a partially extracted prefix. Read the registry header once per run.
    registry = windows.parent.parent / 'system.reg'
    if registry.is_file() and not registry.is_symlink():
        with registry.open('rb') as stream:
            if b'#arch=win32' in stream.read(1024).splitlines():
                return 'i386-windows'
    return 'x86_64-windows'


def check_arch(relative, arch, windows, origin):
    parent = tuple(p.casefold() for p in relative.parent.parts)
    required = None
    if parent[:1] == ('system32',):
        required = spool_arch(relative) or system32_arch(windows)
    elif parent[:1] == ('syswow64',) or parent[:2] == ('microsoft.net', 'framework'):
        required = 'i386-windows'
    elif parent[:2] == ('microsoft.net', 'framework64'):
        required = 'x86_64-windows'
    if required and arch != required:
        raise ValueError(f'no compatible module: {windows / relative} requires {required}, got {origin}')


def template_relative(relative, arch):
    # The spool environment already selects the ABI. Its template stays
    # under System32, including the 32-bit print processor and driver.
    if spool_arch(relative):
        return relative
    # A validated pure Win32 system32 uses the distribution's 32-bit files.
    if arch == 'i386-windows' and relative.parts[0].lower() == 'system32':
        return Path('syswow64', *relative.parts[1:])
    return relative


def selected_mapping(relative, selected, arch):
    """Resolve a declared PE alias without following a link out of this runner."""
    for base in roots(selected):
        entry = base / 'share/default_pfx/drive_c/windows' / template_relative(relative, arch)
        if not entry.is_symlink():
            continue
        target = entry.resolve()
        if (entry.parent.resolve() == entry.parent and target.is_relative_to(selected)
                and target.is_file()):
            layout = module_layout(target.relative_to(selected.parent).parts, target.name)
            if layout and module_arch(layout) == arch and pe_machine(target) == MACHINE[arch]:
                return target
        raise ValueError(f'no compatible module in selected runner template: {entry}')
    return None


def absent_system_module(relative, runner, origin, selected, arch, expected):
    """Distinguish a distribution difference from an unusable replacement."""
    if not system_module(relative, arch, runner, origin):
        return False
    if origin.is_file() and pe_machine(origin) != expected:
        return False
    # Never infer absence from an incomplete installation or a different ABI.
    # Either packaging layout may contain a broken link or a bad PE, and the
    # default prefix can still require a module absent from the library tree.
    complete = False
    for base in (selected / 'files', selected, selected / 'dist'):
        default = base / 'share/default_pfx/drive_c/windows'
        if os.path.lexists(default / template_relative(relative, arch)):
            return False
        if relative.suffix.lower() == '.dll' and any(
                os.path.lexists(candidate) for group in PROTON_PE_GROUPS
                for candidate in provider_candidates(base, arch, group, relative.name)):
            return False
        for lib in library_dirs(arch):
            modules = base / lib / 'wine' / arch
            if os.path.lexists(modules / origin.name) or os.path.lexists(modules / relative.name):
                return False
            if not complete and modules.is_dir() and modules.resolve() == modules:
                complete = all(p.is_file() and not p.is_symlink() and pe_machine(p) == expected
                               for p in (modules / 'ntdll.dll', modules / 'kernel32.dll'))
    return complete


def system_link(link, windows, runners, previous=None):
    if not link.is_symlink():
        return False
    previous = previous or link.resolve()
    if not previous.is_relative_to(runners):
        return False
    if optional_resource(link.relative_to(windows), previous, runners):
        return True
    parts = previous.relative_to(runners).parts
    layout = module_layout(parts, previous.name)
    if not layout:
        return False
    runner = runners / parts[0]
    # Once A is uninstalled there is no template to consult. Defer a
    # same-name PE link so that a verified replacement in B can remain a
    # link for C. This does not grant permission to omit unknown modules:
    # absent_system_module still independently requires system_module.
    if previous.name.casefold() == link.name.casefold() and not runner.exists():
        return True
    return system_module(link.relative_to(windows), module_arch(layout), runner, previous)


OMIT = object()


def runner_file_source(path, runners, selected_runner=None, windows=None, *, materialized=False,
                       previous=None):
    origin = previous or path.resolve()
    parts = origin.relative_to(runners).parts
    if not parts:
        raise ValueError(f'broken runner file link: {path} -> {origin}')
    runner = runners / parts[0]
    foreign = selected_runner is not None and runner != selected_runner
    layout = module_layout(parts, origin.name)
    relative = path.relative_to(windows) if windows else None
    if layout and selected_runner and relative:
        check_arch(relative, module_arch(layout), windows, origin)
    if not foreign and origin.is_file():
        if layout and selected_runner:
            machine = pe_machine(origin)
            if (machine is not None or layout[2] in PROTON_PE_GROUPS) and machine != MACHINE[module_arch(layout)]:
                raise ValueError(f'no compatible module: wrong PE architecture for {path} -> {origin}')
        return origin
    if layout:
        arch = module_arch(layout)
        expected = MACHINE[arch]
        alias = path.name.casefold() != origin.name.casefold()
        if alias and not (relative and declared(relative, runner, origin)):
            if origin.is_file():
                raise ValueError(f'no compatible module: undeclared runner alias {path} -> {origin}')
            raise ValueError(f'broken runner file link: {path} -> {origin}')
        candidate = runner / 'files' / Path(*layout)
        if (not foreign and parts[1:3] == ('lib', 'wine') and runner.resolve() == runner
                and candidate.is_file() and candidate.resolve() == candidate
                and (not selected_runner or pe_machine(candidate) == expected)):
            return candidate
        if selected_runner is not None:
            mapped = None
            if foreign and relative:
                try:
                    mapped = selected_mapping(relative, selected_runner, arch)
                except ValueError:
                    if not origin.is_file():
                        raise ValueError(f'broken runner file link: {path} -> {origin}') from None
                    raise
                if mapped and (layout[2] not in PROTON_PE_GROUPS or alias
                               or mapped.name.casefold() != path.name.casefold()):
                    return mapped
            # A Wine default prefix may also declare a builtin of this name.
            # Prefer the same Proton provider and reject damaged candidates
            # before considering any declared fallback.
            if layout[2] in PROTON_PE_GROUPS:
                name = path.name if alias else origin.name
                for base in roots(selected_runner):
                    for candidate in provider_candidates(base, arch, layout[2], name):
                        if not os.path.lexists(candidate):
                            continue
                        if (candidate.is_file() and candidate.resolve() == candidate
                                and pe_machine(candidate) == expected):
                            return candidate
                        raise ValueError(f'no compatible module for {path}: invalid {layout[2]} module {candidate}')
                if mapped:
                    return mapped
            else:
                for base in roots(selected_runner):
                    for lib in library_dirs(arch):
                        candidate = base / lib / 'wine' / arch / (path.name if alias else origin.name)
                        if (candidate.is_file() and candidate.resolve() == candidate
                                and pe_machine(candidate) == expected):
                            return candidate
            if (foreign and relative and path.name == 'winegstreamer.dll'
                    and (not origin.exists() or origin.is_file())
                    and retired_winegstreamer(path, windows, selected_runner, arch, expected)):
                return OMIT if materialized else None
            if (materialized and foreign and relative and path.name != 'winegstreamer.dll'
                    and (origin.is_file() or not runner.exists())
                    and absent_system_module(relative, runner, origin, selected_runner, arch, expected)):
                return OMIT
            if foreign and origin.is_file():
                raise ValueError(f'no compatible module in selected runner {selected_runner}: {path} -> {origin}')
    if origin.is_file():
        return origin
    raise ValueError(f'broken runner file link: {path} -> {origin}')


def unchanged(private, module):
    return (not private.is_symlink() and private.is_file() and module.is_file()
            and private.stat().st_mtime_ns == module.stat().st_mtime_ns
            and filecmp.cmp(private, module, shallow=False))


def keep_system_link(link, private, windows, selected, previous=None):
    """Keep A, return a valid successor path for a dead link, or mirror local edits."""
    previous = previous or link.resolve()
    if private.is_symlink() or not system_link(link, windows, selected.parent, previous):
        return False
    try:
        module = link_source(link, windows, selected.parent, selected, previous, materialized=True)
    except ValueError:
        return False
    if module is OMIT:
        return not os.path.lexists(private)
    if module is not None and unchanged(private, module):
        return True if previous.is_file() else module
    return False


def optional_resource(relative, origin, runners):
    """Identify Wine fonts and Proton's optional split debugging symbols."""
    if not origin.is_relative_to(runners) or origin.name.casefold() != relative.name.casefold():
        return None
    parts = origin.relative_to(runners).parts
    if relative.parent == Path('Fonts') and relative.suffix.lower() in ('.ttf', '.ttc', '.otf'):
        layout = parts[1:-1]
        if layout[:1] in (('files',), ('dist',)):
            layout = layout[1:]
        if layout[-1:] == ('alt',):
            layout = layout[:-1]
        if layout in (('share', 'fonts'), ('share', 'wine', 'fonts')):
            return 'font'
    if (relative.parent.name.casefold() in ('system32', 'syswow64')
            and len(relative.parts) == 2 and relative.name.lower().endswith(('.dll.debug', '.exe.debug'))):
        binary = origin.name[:-6]
        if module_layout((*parts[:-1], binary), binary):
            return 'debug'
    return None


def replacement_font(path, selected_runner, previous):
    locations = ('share/fonts', 'share/wine/fonts')
    if previous.parent.name == 'alt':
        locations = ('share/fonts/alt', 'share/wine/fonts/alt', *locations)
    for directory in locations:
        for base in roots(selected_runner):
            candidate = base / directory / path.name
            if candidate.is_file() and candidate.resolve() == candidate:
                with candidate.open('rb') as source:
                    signature = source.read(4)
                if signature in (b'\x00\x01\x00\x00', b'OTTO', b'true', b'typ1', b'ttcf'):
                    return candidate
                raise ValueError(f'invalid replacement font: {candidate}')
    return None


def link_source(path, windows, runners, selected, previous, *, materialized):
    """Shared read-only decision for the launcher, return mirror and diagnostic."""
    if selected:
        kind = optional_resource(path.relative_to(windows), previous, runners)
        if kind and (not previous.is_relative_to(selected) or not previous.is_file()):
            if kind == 'font':
                font = replacement_font(path, selected, previous)
                if font:
                    return font
                if previous.is_file():
                    return previous
                return OMIT if materialized else None
            if kind == 'debug' and materialized:
                # A symbol file belongs to one exact build. Let Proton supply
                # its own. Never treat the companion DLL/EXE as optional.
                return OMIT
    return runner_file_source(path, runners, selected, windows, materialized=materialized,
                              previous=previous)


def scan_runner_links(prefix, runners):
    """Report links by runner, without entering symlinked directories or writing."""
    prefix = Path(prefix).resolve(strict=True)
    windows = prefix / 'drive_c/windows'
    if not windows.is_dir() or not windows.resolve().is_relative_to(prefix):
        raise ValueError('missing or redirected Windows directory')
    runners = Path(runners).resolve(strict=True)
    counts = {}
    def onerror(error):
        raise error
    for root, dirs, files in os.walk(windows, followlinks=False, onerror=onerror):
        for name in dirs + files:
            path = Path(root) / name
            if not path.is_symlink():
                continue
            origin = path.resolve()
            if not origin.is_relative_to(runners) or origin == runners:
                continue
            name = origin.relative_to(runners).parts[0]
            counters = counts.setdefault(name, [0, 0])
            counters[0] += 1
            try:
                origin.stat()
            except (FileNotFoundError, NotADirectoryError):
                counters[1] += 1
    return counts


def process_identity(pid):
    """Distinguish a live launcher from a reused PID after a crash or reboot."""
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        return [pid, boot, fields[19]] if fields[0] != 'Z' else None
    except (FileNotFoundError, ProcessLookupError):
        return None


def save_session(state, prefix, runners, pid, plan):
    # A maintenance operation works on the original. Record only managed
    # symlinks, never file contents, registries or paths in the save tree.
    windows = prefix / 'drive_c/windows'
    entries = []
    for path, module, shared, previous in plan:
        if shared or not system_link(path, windows, runners, previous):
            continue
        entries.append([str(path.relative_to(windows)), os.readlink(path),
                        None if module is OMIT else str(module)])
    if not entries:
        return
    owner = process_identity(pid)
    if not owner:
        raise ValueError('missing runner session owner')
    data = dict(prefix=str(prefix), owner=owner, links=entries)
    fd, temporary = tempfile.mkstemp(dir=state.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, state)
    finally:
        Path(temporary).unlink(missing_ok=True)
    print(f'prefix_session_links={len(entries)}', flush=True)


def restore_session(state, prefix, runners, finish):
    if not state.exists():
        return
    data = json.loads(state.read_text())
    owner = data['owner']
    if data['prefix'] != str(prefix):
        raise ValueError('mismatched runner session prefix')
    if finish is not None:
        if owner != process_identity(finish):
            raise ValueError('cannot close a different runner session')
    elif owner == process_identity(owner[0]):
        raise ValueError(f'prefix is in use by another runner session: {prefix}')
    windows = prefix / 'drive_c/windows'
    restored = 0
    for relative, raw, source in data['links']:
        path = windows / relative
        if (not path.is_relative_to(windows) or '..' in Path(relative).parts
                or path.parent.resolve() != path.parent):
            raise ValueError(f'changed parent while restoring runner link: {path}')
        if path.is_symlink() or not path.parent.is_dir():
            continue
        original = (path.parent / raw).resolve()
        if not original.is_relative_to(runners):
            raise ValueError(f'changed runner target: {path}')
        if source is None:
            if os.path.lexists(path):
                continue  # Wine installed its own file here.
        else:
            module = Path(source)
            if (not module.is_relative_to(runners) or module.resolve() != module
                    or not unchanged(path, module)):
                continue  # Preserve new, modified or deliberately deleted files.
            if not original.is_file():
                raw = source
        candidate = path.with_name('.umu-restore-' + uuid.uuid4().hex)
        candidate.symlink_to(raw)
        try:
            os.replace(candidate, path)
        finally:
            candidate.unlink(missing_ok=True)
        restored += 1
    state.unlink()
    print(f'prefix_session_restored={restored}', flush=True)


def isolate(prefix, runners, selected_runner=None, *, materialized=False, defer_modules=False,
            defer_auto=False, session=None, finish=None, recover=False):
    prefix = Path(prefix).resolve(strict=True)
    runners = Path(runners).resolve(strict=True)
    if prefix.is_relative_to(runners):
        raise ValueError('prefix is inside the runner tree')
    # An interrupted Wine session can leave private graphics links. Restore
    # them before walking Windows or undoing an older direct session, even
    # when the next selected runner is Proton. A live Wine lock blocks this.
    if os.path.lexists(prefix / '.umu-wine-graphics'):
        subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('wine-entry.py')),
                        '--recover', str(prefix)], check=True)
    if session is not None and (not selected_runner or materialized or defer_modules or defer_auto):
        raise ValueError('invalid direct session')
    if materialized:
        return prepare(prefix, runners, selected_runner, materialized, defer_modules, defer_auto)
    key = hashlib.sha256(os.fsencode(prefix)).hexdigest()
    state = runners.parent / '.umu-link-state' / (key + '.json')
    if state.parent.is_symlink() or state.is_symlink():
        raise ValueError('redirected runner state')
    # Keep the lock local even for remote game directories. No prefix
    # changes are made by a recovery request when no session was recorded.
    if session is None and not state.exists():
        if finish is not None or recover:
            return
        return prepare(prefix, runners, selected_runner, materialized, defer_modules, defer_auto)
    state.parent.mkdir(mode=0o700, exist_ok=True)
    lock = os.open(state.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Ownership is recorded before the first detach. Release the lock
        # while Wine runs. Later requests check the owner's start time.
        fcntl.flock(lock, fcntl.LOCK_EX)
        restore_session(state, prefix, runners, finish)
        if finish is not None or recover:
            return
        return prepare(prefix, runners, selected_runner, materialized, defer_modules, defer_auto,
                       session, state)
    finally:
        os.close(lock)


def prepare(prefix, runners, selected_runner, materialized, defer_modules, defer_auto,
            session=None, state=None):
    system32_arch.cache_clear()
    if selected_runner is not None:
        selected_path = Path(selected_runner).absolute()
        selected_runner = selected_path.resolve(strict=True)
        if (selected_path.is_symlink() or selected_runner.parent != runners or not selected_runner.is_dir()):
            raise ValueError('selected runner must be a real direct child of the runner tree')
    if materialized and (prefix.parent.name != 'materialized-prefixes' or selected_runner is None):
        raise ValueError('runner switching requires a materialized prefix and a selected runner')
    if defer_auto and (selected_runner or materialized or defer_modules):
        raise ValueError("automatic guard requires an unresolved selection")
    if defer_modules and (materialized or selected_runner is None):
        raise ValueError('only the guard may defer system links to a selected wrapper')
    windows = prefix / 'drive_c/windows'
    if not windows.exists():
        return
    if not windows.resolve().is_relative_to(prefix):
        raise ValueError('Windows directory escapes the prefix')
    plan, problems = [], []
    def scan_error(error):
        problems.append(str(error))
    for root, dirs, files in os.walk(windows, followlinks=False, onerror=scan_error):
        for name in dirs:
            path = Path(root) / name
            try:
                if path.is_symlink() and path.resolve().is_relative_to(runners):
                    problems.append(f'runner directory link requires manual repair: {path}')
            except (OSError, RuntimeError) as error:
                problems.append(f'{path}: {error}')
        for name in files:
            path = Path(root) / name
            try:
                linked = path.is_symlink() and path.resolve().is_relative_to(runners)
                shared = not path.is_symlink() and path.stat().st_nlink > 1
                if not linked and not shared:
                    continue
                # The guard runs against the original before the launcher
                # sees the private copy. Preserve the runner identity there.
                if linked and (defer_modules or defer_auto):
                    previous = path.resolve()
                    parts = previous.relative_to(runners).parts
                    if parts and (defer_modules or parts[0].endswith('-UMU')):
                        layout = module_layout(parts, previous.name)
                        if layout:
                            check_arch(path.relative_to(windows), module_arch(layout), windows, previous)
                        if system_link(path, windows, runners):
                            continue
                previous = path.resolve()
                origin = (link_source(path, windows, runners, selected_runner, previous,
                                      materialized=(materialized or session is not None))
                          if linked else previous)
                plan.append((path, origin, shared, previous))
            except (OSError, ValueError, RuntimeError) as error:
                problems.append(str(error))
    if problems:
        raise ValueError(f'prefix isolation preflight failed ({len(problems)} unresolved entries):\n'
                         + '\n'.join(problems))
    # Validate every link before detaching files. An unknown missing component
    # must not leave a partially repaired maintenance prefix.
    if session is not None:
        save_session(state, prefix, runners, session, plan)
    omitted = 0
    for path, origin, shared, previous in plan:
        if origin is None or origin is OMIT:
            if not path.is_symlink() or path.resolve() != previous:
                raise ValueError(f'runner link changed during preflight: {path}')
            path.unlink()
            if origin is OMIT:
                omitted += 1
                print(f'prefix_omitted_module={path} previous_target={previous}', flush=True)
                continue
            kind = 'media' if path.name == 'winegstreamer.dll' else 'font'
            print(f'prefix_removed_stale_{kind}_link={path} previous_target={previous}', flush=True)
            continue
        fd, temporary = tempfile.mkstemp(prefix='.umu-detach-', dir=path.parent)
        os.close(fd)
        try:
            shutil.copy2(origin, temporary)
            os.chmod(temporary, os.stat(temporary).st_mode | 0o200)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        if previous != origin:
            print(f'prefix_repaired_link={path} previous_target={previous} replacement={origin}', flush=True)
        print(f'prefix_detached={path} previous_target={previous} hardlink={int(shared)}', flush=True)
    if materialized:
        print(f'prefix_omitted_modules={omitted}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('--runners', default='/userdata/system/wine/custom')
    parser.add_argument('--selected-runner')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--session', type=int, help='reversible isolation, owned by launcher PID')
    modes.add_argument('--finish-session', type=int, help='restore unchanged system links for PID')
    modes.add_argument('--recover', action='store_true', help='restore abandoned sessions only')
    modes.add_argument('--materialized', action='store_true',
                        help='omit obsolete foreign system modules in a temporary prefix')
    parser.add_argument('--defer-modules', action='store_true',
                        help='guard only: leave system module links to the managed launcher')
    parser.add_argument('--defer-auto', action='store_true', help='unresolved guard selection')
    parser.add_argument('--scan', action='store_true', help='report Windows runner links without changes')
    args = parser.parse_args()
    if args.scan:
        for runner, (total, missing) in sorted(scan_runner_links(args.prefix, args.runners).items()):
            print(total, missing, runner.replace('\n', '?').replace('\r', '?'))
    else:
        isolate(args.prefix, args.runners, args.selected_runner, materialized=args.materialized,
                defer_modules=args.defer_modules, defer_auto=args.defer_auto,
                session=args.session, finish=args.finish_session, recover=args.recover)
