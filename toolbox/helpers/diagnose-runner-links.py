#!/usr/bin/env python3
"""Compare Windows links with the installed runners. Never invoke Wine or write a prefix."""
import argparse
from collections import Counter
from contextlib import contextmanager
import filecmp
from functools import lru_cache
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

TOOL = Path(__file__).resolve().parents[1]
OVERLAY = TOOL / 'overlay'
SCRIPTS = ('bin/wine', 'umu-batocera/prefix-isolation.py', 'umu-batocera/prefix-copy.py')
WIN = Path('drive_c/windows')
# Only the Toolbox code is loaded. A foreign runner is data, never a Python module.
COPY = runpy.run_path(str(OVERLAY / SCRIPTS[2]))
RULES = COPY['module_rules']()
BINARY = {'.dll', '.drv', '.exe', '.sys', '.ocx', '.cpl', '.ax', '.acm', '.scr', '.msstyles'}


def display(*items):
    print(' '.join(''.join(c if c.isprintable() else '?' for c in str(item)) for item in items),
          flush=True)


def same_integration(runner):
    for name in SCRIPTS:
        path = runner / name
        if not path.is_file() or path.resolve() != path or not filecmp.cmp(
                path, OVERLAY / name, shallow=False):
            return False
    return True


@contextmanager
def game_view(path):
    resolved = path.resolve(strict=True)
    if resolved.is_dir():
        yield resolved, resolved
        return
    if not resolved.is_file() or path.suffix.casefold() != '.wsquashfs':
        raise ValueError('Expected .wine, .wsquashfs or a mounted prefix')
    with resolved.open('rb') as stream:
        if stream.read(4) != b'hsqs':
            raise ValueError('Invalid SquashFS header')
    # Never bind an upperdir or fall back to a host-visible mount. Avoid
    # recursive deletion even if the device cannot be unmounted cleanly.
    COPY['private_namespace']()
    target = Path(tempfile.mkdtemp(prefix='umu-check-', dir='/tmp'))
    try:
        subprocess.run(['mount', '-t', 'squashfs', '-o', 'loop,ro,nosuid,nodev,noexec',
                        '--', str(resolved), str(target)], check=True)
        try:
            yield target, Path('/run/wine') / path.name
        finally:
            subprocess.run(['umount', str(target)], check=True)
    finally:
        target.rmdir()


@contextmanager
def bottle_view(archive, bottle):
    """Reconstruct a runner's merged game with two read-only lower layers."""
    if bottle.resolve() != bottle or not bottle.is_dir() or any(
            c in str(bottle) for c in (',', ':', '\\', '\n')):
        raise ValueError(f'Cannot use this bottle as a read-only overlay layer: {bottle}')
    target = Path(tempfile.mkdtemp(prefix='umu-check-bottle-', dir='/tmp'))
    try:
        options = f'ro,nodev,nosuid,noexec,lowerdir={bottle}:{archive}'
        subprocess.run(['mount', '-t', 'overlay', '-o', options, 'overlay', str(target)], check=True)
        try:
            yield target
        finally:
            subprocess.run(['umount', str(target)], check=True)
    finally:
        target.rmdir()


def links(windows, canonical, runners):
    if not windows.is_dir() or windows.resolve() != windows:
        raise ValueError('drive_c/windows missing or redirected')
    def fail(error):
        raise error
    entries, issues = [], []
    for root, dirs, names in os.walk(windows, followlinks=False, onerror=fail):
        for name in sorted(dirs + names):
            link = Path(root) / name
            if not link.is_symlink():
                continue
            relative = link.relative_to(windows)
            try:
                raw = os.readlink(link)
                origin = COPY['relative_module'](canonical / WIN / relative, raw, runners)
                if origin is None:
                    origin = link.resolve()
                    if not origin.is_relative_to(runners):
                        if not origin.exists() and 'wine/custom/' in raw:
                            issues.append((relative, 'unresolved runner link'))
                        continue
                    if not os.path.isabs(raw):
                        issues.append((relative, 'relative link cannot be rebased'))
                if name in dirs or origin == runners:
                    issues.append((relative, 'runner directory link'))
                    continue
                managed = RULES['system_link'](link, windows, runners, origin)
                entries.append((link, relative, origin, managed))
            except (OSError, ValueError, RuntimeError) as error:
                issues.append((relative, str(error)))
    return entries, issues


def compare(entries, windows, runners, selected, details, *, removed=False):
    counts = Counter()
    for path, relative, previous, managed in entries:
        try:
            # Non-deferred entries are checked against the original by the
            # guard. The other links are resolved in a private working copy.
            result = RULES['link_source'](path, windows, runners, selected, previous,
                                          materialized=managed)
            if result is RULES['OMIT'] or result is None:
                counts['omit'] += 1
                if details:
                    display('    OMIT', relative)
            elif not result.is_relative_to(selected) and relative.suffix.lower() in BINARY:
                counts['warnings'] += 1
                display('    FOREIGN', relative, '->', result)
            elif result != previous:
                counts['replace'] += 1
                if details:
                    display('    REPLACE', relative, '->', result)
        except (ValueError, RuntimeError, OSError) as error:
            counts['blocked'] += 1
            display('    RISK' if removed else '    BLOCK', relative, '|', error)
    return counts


def audit(args):
    def tr(fr, en):
        return fr if args.lang == 'fr' else en
    # Cache reads only within this diagnostic process. No mutable launcher
    # state, session recovery or copies are involved in the simulation.
    rules = RULES['link_source'].__globals__
    for key in ('pe_machine', 'selected_mapping'):
        rules[key] = lru_cache(maxsize=65536)(rules[key])
    root = args.runners.resolve(strict=True)
    result = Counter()
    selected, sources = [], []
    display(tr('Contrôle des liens Windows en lecture seule', 'Read-only Windows link check'))
    display(tr('OMIT = omission normale, BLOCK = refus, FOREIGN = fichier d’un autre runner',
               'OMIT = normal omission, BLOCK = refusal, FOREIGN = file from another runner'))
    for runner in sorted(root.glob('*-UMU')):
        try:
            if runner.is_symlink() or not runner.is_dir() or not same_integration(runner):
                result['incomplete'] += 1
                display('  SKIP', runner.name, tr('intégration absente ou différente',
                                                'missing or different integration'))
                continue
            selected.append(runner)
            if args.prefix is None:
                candidates = [base / 'share/default_pfx' for base in RULES['roots'](runner)]
                templates = [p for p in candidates if (p / WIN).is_dir()]
                if not templates and (runner / 'wine-components.json').is_file():
                    display('  WINE', runner.name, tr('cible uniquement, sans modèle Proton',
                                                     'destination only, no Proton template'))
                    continue
                if not templates:
                    result['incomplete'] += 1
                    display('  SKIP', runner.name, tr('modèle introuvable', 'missing template'))
                for prefix in templates:
                    sources.append((runner, prefix))
        except (ValueError, OSError, RuntimeError) as error:
            display('  SKIP', runner.name, error)
            result['incomplete'] += 1

    def check(label, prefix, canonical, producer=None, destinations=None):
        RULES['system32_arch'].cache_clear()
        windows = prefix / WIN
        display(tr('Source', 'Source'), label)
        entries, issues = links(windows, canonical, root)
        for rel, error in issues:
            display('  WARN', rel, '|', error)
        result['warnings'] += len(issues)
        if not entries:
            result['incomplete'] += 1
            display('  SKIP', tr('Aucun lien de runner comparable.', 'No comparable runner links.'))
            return
        owners = Counter(item[2].relative_to(root).parts[0] for item in entries)
        for name, count in sorted(owners.items()):
            display('  ', name, count, tr('liens', 'links'),
                    '' if (root / name).is_dir() else tr('(runner absent)', '(runner missing)'))
        # A template can justify a nonstandard alias only while its creator
        # exists. Model that loss in memory, never rename the actual runner.
        missing = root / '.umu-simulated-absent'
        removed = []
        if producer and not os.path.lexists(missing):
            for path, relative, origin, managed in entries:
                if origin.is_relative_to(producer):
                    previous = missing / origin.relative_to(producer)
                    known = RULES['system_link'](path, windows, root, previous)
                    removed.append((path, relative, previous, known))
        for target in selected if destinations is None else destinations:
            if producer == target:
                continue
            display('  ->', target.name)
            counts = compare(entries, windows, root, target, args.details)
            result.update(counts)
            result['pairs'] += 1
            display('    BLOCK', counts['blocked'], 'FOREIGN', counts['warnings'],
                    'REPLACE', counts['replace'], 'OMIT', counts['omit'])
            if removed:
                risk = compare(removed, windows, root, target, False, removed=True)
                result['risks'] += risk['blocked']

    if args.prefix is not None:
        image = args.prefix.is_file()
        with game_view(args.prefix) as (prefix, canonical):
            if not image:
                check(args.prefix, prefix, canonical)
            else:
                bare = []
                for runner in selected:
                    bottle = args.bottles / runner.name / (args.prefix.name + '.wine')
                    if not os.path.lexists(bottle):
                        bare.append(runner)
                        continue
                    try:
                        with bottle_view(prefix, bottle) as merged:
                            check(bottle, merged, canonical, destinations=[runner])
                    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
                        display('  SKIP', bottle, error)
                        result['incomplete'] += 1
                if bare:
                    check(args.prefix, prefix, canonical, destinations=bare)
    else:
        display(tr('RISK = refus simulé si on retire le runner d’origine',
                   'RISK = predicted refusal if the original runner is removed'))
        for runner, template in sources:
            try:
                check(template, template, template, runner)
            except (OSError, RuntimeError, ValueError) as error:
                display('  SKIP', runner.name, error)
                result['incomplete'] += 1
    if not result['pairs']:
        result['incomplete'] += 1
        display(tr('Aucune comparaison possible.', 'No comparisons possible.'))
    display(tr('Comparaisons', 'Comparisons'), result['pairs'], '| BLOCK', result['blocked'],
            '| WARN', result['warnings'], '| RISK', result['risks'], '| SKIP', result['incomplete'])
    display(tr('Ce contrôle ne lance aucun jeu et ne valide ni le registre ni les DLL locales.',
               'No game was started. Registry and local DLLs are outside the scope of this check.'))
    if result['incomplete']:
        return 2
    return int(bool(result['blocked'] or result['warnings'] or result['risks']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lang', choices=('fr', 'en'), default='fr')
    parser.add_argument('--runners', type=Path, default=Path('/userdata/system/wine/custom'))
    parser.add_argument('--bottles', type=Path, default=Path('/userdata/system/wine-bottles/windows'))
    parser.add_argument('--prefix', type=Path, help='Prefix directory or .wsquashfs image')
    parser.add_argument('--details', action='store_true', help='List replacements and omissions')
    options = parser.parse_args()
    try:
        sys.exit(audit(options))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        display('INCOMPLET' if options.lang == 'fr' else 'INCOMPLETE', exc)
        sys.exit(2)
