#!/usr/bin/env python3
"""Detach Windows files pointing into runners without traversing save links."""
import argparse
import filecmp
import os
from pathlib import Path
import re
import shutil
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
    if path != windows / directory / 'winegstreamer.dll':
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


def module_layout(parts, name):
    """Return a recognized Wine PE layout relative to a runner's library root."""
    layout = parts[1:]
    if layout[:1] in (('files',), ('dist',)):
        layout = layout[1:]
    if (len(layout) == 4 and layout[1] == 'wine'
            and layout[2] in ('i386-windows', 'x86_64-windows')
            and layout[0] in library_dirs(layout[2])
            and layout[3].casefold() == name.casefold()):
        return layout
    return None


def system_module(relative, arch, runner, origin):
    """Only Wine's system locations, never an arbitrary application subdirectory."""
    directory = 'system32' if arch == 'x86_64-windows' else 'syswow64'
    parent = tuple(p.casefold() for p in relative.parent.parts)
    if parent[:1] == ('microsoft.net',):
        framework = 'framework64' if arch == 'x86_64-windows' else 'framework'
        return (len(parent) == 3 and parent[1] == framework
                and re.fullmatch(r'v[0-9]+(?:\.[0-9]+){1,3}', parent[2]) is not None
                and relative.suffix.casefold() in ('.dll', '.exe'))
    if parent == (directory,):
        return relative.suffix.casefold() in {
            '.dll', '.drv', '.exe', '.sys', '.ax', '.cpl', '.acm', '.ocx',
        }
    if parent == (directory, 'drivers'):
        return relative.suffix.casefold() == '.sys'
    if parent[:1] in (('system32',), ('syswow64',)):
        return (len(parent) == 4 and parent[:3] == (directory, 'driverstore', 'filerepository')
                and '.inf_' in parent[3] and relative.suffix.casefold() in ('.dll', '.sys'))
    # Other Wine components can live outside the standard directories.
    # Require the old distribution itself to declare this exact mapping.
    # A matching filename or a link created by the game is insufficient.
    if not origin.is_file():
        return False
    for base in (runner / 'files', runner, runner / 'dist'):
        template = base / 'share/default_pfx/drive_c/windows' / relative
        if (template.is_symlink() and template.parent.resolve() == template.parent
                and template.resolve() == origin):
            return True
    return False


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
        if os.path.lexists(default / relative):
            return False
        for lib in library_dirs(arch):
            modules = base / lib / 'wine' / arch
            if os.path.lexists(modules / origin.name):
                return False
            if not complete and modules.is_dir() and modules.resolve() == modules:
                complete = all(p.is_file() and not p.is_symlink() and pe_machine(p) == expected
                               for p in (modules / 'ntdll.dll', modules / 'kernel32.dll'))
    return complete


def system_link(link, windows, runners):
    if not link.is_symlink():
        return False
    previous = link.resolve()
    if not previous.is_relative_to(runners):
        return False
    parts = previous.relative_to(runners).parts
    layout = module_layout(parts, link.name)
    return bool(layout and system_module(link.relative_to(windows), layout[2], runners / parts[0], previous))


OMIT = object()


def runner_file_source(path, runners, selected_runner=None, windows=None, *, materialized=False):
    origin = path.resolve()
    parts = origin.relative_to(runners).parts
    if not parts:
        raise ValueError(f'broken runner file link: {path} -> {origin}')
    runner = runners / parts[0]
    foreign = selected_runner is not None and runner != selected_runner
    if not foreign and origin.is_file():
        return origin
    # The architecture directory contains PE modules with many extensions:
    # themes (.msstyles), drivers (.drv/.sys), control panels (.cpl), etc.
    # For a different runner, the PE header below is authoritative.
    layout = module_layout(parts, path.name)
    if layout:
        # Never let another installed runner win the same-runner layout repair.
        candidate = runner / 'files' / Path(*layout)
        if (not foreign and parts[1:3] == ('lib', 'wine') and runner.resolve() == runner
                and candidate.is_file() and candidate.resolve() == candidate):
            return candidate
        if selected_runner is not None:
            expected = 0x14c if layout[2] == 'i386-windows' else 0x8664
            for base in (selected_runner / 'files', selected_runner, selected_runner / 'dist'):
                for lib in library_dirs(layout[2]):
                    candidate = base / lib / Path(*layout[1:])
                    if (candidate.is_file() and candidate.resolve() == candidate
                            and pe_machine(candidate) == expected):
                        return candidate
            if (foreign and windows is not None and path.name == 'winegstreamer.dll'
                    and (not origin.exists() or origin.is_file())
                    and retired_winegstreamer(path, windows, selected_runner, layout[2], expected)):
                # The replacement has its own DLL name. Never rename or copy it here.
                return None
            if (materialized and foreign and windows is not None
                    and path.name != 'winegstreamer.dll'
                    and (origin.is_file() or not runner.exists())
                    and absent_system_module(path.relative_to(windows), runner, origin, selected_runner,
                                             layout[2], expected)):
                return OMIT
            if foreign and origin.is_file():
                raise ValueError(f'no compatible module in selected runner {selected_runner}: {path} -> {origin}')
    # Preserve nonstandard private resources we cannot identify as Wine modules.
    if origin.is_file():
        return origin
    raise ValueError(f'broken runner file link: {path} -> {origin}')


def keep_system_link(link, private, windows, selected):
    """Recheck the original on return, including after interrupted-session reuse.

    An absent module in B must still be available when switching back to A.
    Also keep the provenance of an unmodified private copy. If Wine or the
    game actually replaced the file, the normal mirror takes precedence.
    """
    if private.is_symlink() or not system_link(link, windows, selected.parent):
        return False
    try:
        module = runner_file_source(link, selected.parent, selected, windows, materialized=True)
    except ValueError:
        return False
    if module is OMIT:
        return not os.path.lexists(private)
    return (module is not None and link.is_file() and private.is_file()
            and private.stat().st_mtime_ns == module.stat().st_mtime_ns
            and filecmp.cmp(private, module, shallow=False))


def runner_font(path, windows, runners, selected_runner):
    """Only consider Wine font links from another runner or a missing file."""
    if path.parent != windows / 'Fonts' or path.suffix.lower() not in ('.ttf', '.ttc', '.otf'):
        return False
    origin = path.resolve()
    if not origin.is_relative_to(runners) or (origin.exists() and origin.is_relative_to(selected_runner)):
        return False
    parts = origin.relative_to(runners).parts
    layout = parts[1:]
    if layout[:1] in (('files',), ('dist',)):
        layout = layout[1:]
    return (layout[:-1] in (('share', 'fonts'), ('share', 'wine', 'fonts'))
            and layout[-1].casefold() == path.name.casefold())


def replacement_font(path, selected_runner):
    for base in (selected_runner / 'files', selected_runner, selected_runner / 'dist'):
        for directory in ('share/fonts', 'share/wine/fonts'):
            candidate = base / directory / path.name
            if candidate.is_file() and candidate.resolve() == candidate:
                with candidate.open('rb') as source:
                    signature = source.read(4)
                if signature in (b'\x00\x01\x00\x00', b'OTTO', b'true', b'typ1', b'ttcf'):
                    return candidate
                raise ValueError(f'invalid replacement font: {candidate}')
    return None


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


def isolate(prefix, runners, selected_runner=None, *, materialized=False, defer_modules=False):
    prefix = Path(prefix).resolve(strict=True)
    runners = Path(runners).resolve(strict=True)
    if selected_runner is not None:
        selected_path = Path(selected_runner).absolute()
        selected_runner = selected_path.resolve(strict=True)
        if (selected_path.is_symlink() or selected_runner.parent != runners or not selected_runner.is_dir()):
            raise ValueError('selected runner must be a real direct child of the runner tree')
    if prefix.is_relative_to(runners):
        raise ValueError('prefix is inside the runner tree')
    if materialized and (prefix.parent.name != 'materialized-prefixes' or selected_runner is None):
        raise ValueError('runner switching requires a materialized prefix and a selected runner')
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
                if defer_modules and linked and system_link(path, windows, runners):
                    continue
                if linked and selected_runner is not None and runner_font(path, windows, runners, selected_runner):
                    origin = replacement_font(path, selected_runner)
                    if origin is None and path.is_file():
                        origin = path.resolve()
                else:
                    origin = (runner_file_source(path, runners, selected_runner, windows,
                                                 materialized=materialized) if linked else path.resolve())
                plan.append((path, origin, shared, path.resolve()))
            except (OSError, ValueError, RuntimeError) as error:
                problems.append(str(error))
    if problems:
        raise ValueError(f'prefix isolation preflight failed ({len(problems)} unresolved entries):\n'
                         + '\n'.join(problems))
    # Validate every link before detaching files. An unknown missing component
    # must not leave a partially repaired maintenance prefix.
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
    parser.add_argument('--materialized', action='store_true',
                        help='omit obsolete foreign system modules in a temporary prefix')
    parser.add_argument('--defer-modules', action='store_true',
                        help='guard only: leave system module links to the managed launcher')
    parser.add_argument('--scan', action='store_true', help='report Windows runner links without changes')
    args = parser.parse_args()
    if args.scan:
        for runner, (total, missing) in sorted(scan_runner_links(args.prefix, args.runners).items()):
            print(total, missing, runner.replace('\n', '?').replace('\r', '?'))
    else:
        isolate(args.prefix, args.runners, args.selected_runner, materialized=args.materialized,
                defer_modules=args.defer_modules)
