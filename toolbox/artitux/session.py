#!/usr/bin/env python3
"""Opt-in session supervisor for UMU games on Batocera."""
import ctypes as C
import fcntl
import json
import os
from pathlib import Path
import pwd
import secrets
import signal
import stat
import subprocess as sp
import sys
import tempfile
import time
from contextlib import ExitStack

import hashlib
import platform
import shutil
import runpy
import re

ROOT = Path("/userdata/system/umu/artitux-session")
MODULES = Path("/sys/module")
BOOT_KERNEL = Path("/boot/boot/linux")
GLIBC_LOADERS = (Path("/lib64/ld-linux-x86-64.so.2"), Path("/lib/ld-linux-x86-64.so.2"))
HERE = Path(__file__).resolve().parent
MODULE_NAMES = ('cpuid_fault_emulation', 'artitux_kmod')


class Adresse(C.Structure):
    _fields_ = [("family", C.c_int), ("length", C.c_int), ("address", C.c_void_p)]


class Identite(C.Structure):
    _fields_ = [("typelength", C.c_int), ("valuelength", C.c_int),
                ("type", C.c_char_p), ("value", C.c_char_p)]


def autoriser_x11(fin):
    pid = sp.check_output(["pgrep", "-o", "-x", "emulationstatio"], text=True).strip()
    env = dict(s.split(b"=", 1) for s in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if b"=" in s)
    if b"XAUTHORITY" in env:
        os.environ["XAUTHORITY"] = os.fsdecode(env[b"XAUTHORITY"])
    x = C.CDLL("libX11.so.6")
    ptr = C.c_void_p
    x.XOpenDisplay.argtypes = [C.c_char_p]
    x.XOpenDisplay.restype = ptr
    x.XCloseDisplay.argtypes = [ptr]
    x.XSync.argtypes = [ptr, C.c_int]
    for f in (x.XAddHost, x.XRemoveHost):
        f.argtypes = [ptr, C.POINTER(Adresse)]
    d = x.XOpenDisplay(b":0")
    if not d:
        raise RuntimeError("Affichage ES inaccessible")
    fin.callback(x.XCloseDisplay, d)
    x.XListHosts.argtypes = [ptr, C.POINTER(C.c_int), C.POINTER(C.c_int)]
    x.XListHosts.restype = C.POINTER(Adresse)
    x.XFree.argtypes = [ptr]
    n, enabled = C.c_int(), C.c_int()
    hosts = x.XListHosts(d, C.byref(n), C.byref(enabled))
    try:
        for i in range(n.value):
            if hosts[i].family == 5 and hosts[i].address:
                ident = C.cast(hosts[i].address, C.POINTER(Identite)).contents
                if ident.type == b"localuser" and ident.value == b"nobody":
                    return
    finally:
        if hosts:
            x.XFree(hosts)
    ident = Identite(9, 6, b"localuser", b"nobody")
    adresse = Adresse(5, 0, C.cast(C.pointer(ident), ptr))
    x.XAddHost(d, C.byref(adresse))
    fin.callback(x.XRemoveHost, d, C.byref(adresse))
    x.XSync(d, 0)


def run(*args):
    sp.run(args, check=True, timeout=30)


def unload(name):
    for _ in range(50):
        if (MODULES / name / 'refcnt').read_text().strip() == '0':
            break
        time.sleep(0.1)
    run('rmmod', name)


def restore_kvm():
    if any((MODULES / m).exists() for m in ('artitux_kmod', 'cpuid_fault_emulation')):
        raise RuntimeError("Module Artitux encore actif. Redémarrer Batocera.")
    run('modprobe', 'kvm_amd')
    print("KVM restauré", flush=True)


def children():
    own_pid = os.getpid()
    result = []
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            fields = (proc / 'stat').read_text(errors='replace').rsplit(')', 1)[1].split()
            if int(fields[1]) == own_pid:
                result.append(int(proc.name))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return result


def shutdown(proc):
    # This supervisor is a subreaper. Detached grandchildren become its own
    # children when their parents exit, including Wine services inside UMU.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            proc.poll()
            while True:
                try:
                    if os.waitpid(-1, os.WNOHANG)[0] == 0:
                        break
                except ChildProcessError:
                    break
            pids = children()
            if not pids:
                return
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
            time.sleep(.15)
    raise RuntimeError("Processus de la session encore présents")


class HostDiagnostic(RuntimeError):
    """Keep the short dialog separate from the runner's detailed report."""
    def __init__(self, message, *, alternatives=(), **details):
        super().__init__(message)
        self.details = details
        self.alternatives = alternatives


def read_host_info(path, label):
    try:
        return path.read_text()
    except (OSError, UnicodeError) as error:
        raise HostDiagnostic(f"Impossible de lire {label} ({path}).",
                             reason="host_read_error", path=str(path), error=str(error)) from error


def identify_host():
    metadata = Path('/usr/share/batocera')
    cpu = read_host_info(Path('/proc/cpuinfo'), "les informations du processeur").split('\n\n')[0]
    fields = dict((k.strip(),v.strip()) for k,v in
                  (line.split(':',1) for line in cpu.splitlines() if ':' in line))
    return dict(version=read_host_info(metadata/'batocera.version', "la version de Batocera").strip(),
                arch=read_host_info(metadata/'batocera.arch', "l’architecture de Batocera").strip(),
                machine=platform.machine(), kernel=platform.release(),
                model=fields.get('model name') or None,
                vendor=fields.get('vendor_id','inconnu'), flags=fields.get('flags','').split())


def check_additional_image(image, required_arch):
    # A generic x86_64 image can boot on a CPU below the module build target.
    with BOOT_KERNEL.open("rb") as kernel:
        digest = hashlib.file_digest(kernel, "sha256").hexdigest()
    if digest != image["kernel_sha256"]:
        raise RuntimeError("L’empreinte du noyau Batocera diffère de celle validée pour ce lot.")
    for loader in GLIBC_LOADERS:
        if loader.is_file():
            caps = sp.check_output([loader, "--help"], text=True, env={"LC_ALL": "C"}, timeout=5)
            if any(line.strip() == f"{required_arch} (supported, searched)" for line in caps.splitlines()):
                return
    raise RuntimeError(f"La glibc ne confirme pas le niveau CPU {required_arch} requis pour ce lot.")


def host_mismatch(host, examined):
    """Explain a refusal only. Never combine fields from different images."""
    labels = {'version': 'Version de Batocera', 'arch': 'Architecture de l’image',
              'kernel': 'Noyau Linux', 'machine': 'Architecture machine', 'vendor': 'Fabricant CPU'}
    actual = {key: host[key] for key in labels}
    actual['model'] = host.get('model')
    if not examined:
        return HostDiagnostic("Aucun lot Artitux disponible.\nAucun profil compat.json trouvé.",
                              reason='no_profiles', detected=actual)

    flags = {}
    profiles = []
    for path, spec in examined:
        flag = spec['flag']
        flags[flag] = flag in host['flags'] if host['flags'] else None
        for image in [spec, *spec.get('additional_images', [])]:
            expected = {key: spec[key] for key in ('kernel', 'machine', 'vendor')}
            expected.update(version=image['version'], arch=image['arch'])
            failed = [key for key in labels if expected[key] != actual[key]]
            if not flags[flag]:
                failed.append(flag)
            profiles.append(dict(bundle=Path(path).name, expected=expected, flag=flag, failed=failed))

    # Prefer the exact Batocera build, even if a different image matches more CPU fields.
    def distance(profile):
        expected = profile['expected']
        return (expected['version'] != actual['version'],
                expected['version'].partition(' ')[0] != actual['version'].partition(' ')[0],
                len(profile['failed']), expected['arch'] != actual['arch'])

    profiles.sort(key=distance)
    reference = profiles[0]
    lines = ["Aucun lot Artitux ne correspond aux informations détectées.",
             actual['model'] or "Modèle du processeur non renseigné."]
    # A different build's kernel or architecture is not a requirement for this one.
    failures = ['version'] if 'version' in reference['failed'] else reference['failed']
    for key in failures:
        if key == 'version':
            lines.append(f"Aucun profil installé pour Batocera {actual[key]}."
                         if actual[key] else "Version de Batocera non renseignée.")
        elif key == reference['flag']:
            feature = 'AMD-V (SVM)' if key == 'svm' else key.upper()
            if flags[key] is None:
                lines.append(f"{feature} non vérifiable. Liste des fonctions CPU indisponible.")
            else:
                lines.append(f"Linux ne signale pas {feature} dans /proc/cpuinfo.")
        else:
            found = actual[key] or 'non renseigné'
            lines.append(f"{labels[key]} — {found} (attendu {reference['expected'][key]})")
    return HostDiagnostic('\n'.join(lines), reason='no_matching_profile',
                          detected=actual, flags=flags, reference=reference,
                          alternatives=profiles[1:])


def select_bundle(host, manifests):
    examined = []
    for path, spec in manifests:
        examined.append((path, spec))
        if any(spec[key] != host[key] for key in ('kernel', 'machine', 'vendor')):
            continue
        if spec['flag'] not in host['flags']:
            continue
        if spec['version'] == host['version'] and spec['arch'] == host['arch']:
            return path, spec
        for image in spec.get('additional_images', []):
            if image['version'] == host['version'] and image['arch'] == host['arch']:
                check_additional_image(image, spec['arch'])
                return path, spec
    raise host_mismatch(host, examined)


def read_manifest(path):
    try:
        spec = json.loads(path.read_text())
        if not isinstance(spec, dict):
            raise ValueError("Objet JSON attendu")
        return spec
    except (OSError, ValueError) as error:
        raise HostDiagnostic(f"Profil Artitux illisible ou invalide.\n{path}",
                             reason='manifest_error', path=str(path), error=str(error)) from error


def modules_for_host():
    manifests = ((p.parent, read_manifest(p))
                 for p in sorted((HERE/'modules').glob('*/compat.json')))
    host = identify_host()
    try:
        base, spec = select_bundle(host, manifests)
    except KeyError as error:
        raise HostDiagnostic(f"Profil compat.json incomplet. Champ manquant — {error.args[0]}",
                             reason='manifest_error', missing_key=error.args[0]) from error
    for name in MODULE_NAMES:
        path = base/(name+'.ko')
        if hashlib.sha256(path.read_bytes()).hexdigest() != spec['sha256'][name]:
            raise RuntimeError(f'Module modifié : {name}')
        magic = sp.check_output(['modinfo','-F','vermagic',path],text=True).strip()
        if magic != spec['vermagic']:
            raise RuntimeError(f'vermagic inattendu : {name}')
    return base


def notify_failure(error):
    title = 'UMU Runner Toolbox — Artitux'
    message = str(error)
    print(f'{title} : {message}', file=sys.stderr, flush=True)
    if isinstance(error, HostDiagnostic):
        print('umu_host_check=' + json.dumps(error.details, ensure_ascii=False),
              file=sys.stderr, flush=True)
        for profile in error.alternatives:
            print('umu_host_alternative=' + json.dumps(profile, ensure_ascii=False),
                  file=sys.stderr, flush=True)
    env = dict(os.environ)
    env.setdefault('DISPLAY', ':0')
    commands = [
        ['yad','--center','--on-top','--no-markup','--width=570','--timeout=20',
         '--title',title,'--button=OK:0','--text',message],
        ['zenity','--error','--no-markup','--timeout=20','--title',title,'--text',message],
        ['xmessage','-center','-timeout','20','-title',title,'-buttons','OK:0',message],
    ]
    for command in commands:
        if shutil.which(command[0]):
            try:
                status = sp.run(command, env=env, timeout=24).returncode
                if status in (0,5,70,252):
                    return
            except sp.TimeoutExpired:
                return
            except OSError:
                continue


def kernel(fin, base):
    if any((MODULES/name).exists() for name in MODULE_NAMES):
        raise RuntimeError('Un module Artitux est déjà utilisé')
    amd = (MODULES/'kvm_amd').exists()
    kvm = (MODULES/'kvm').exists()
    if amd and (MODULES/'kvm_amd/refcnt').read_text().strip() != '0':
        raise RuntimeError('KVM AMD est occupé')
    if amd:
        run('modprobe','-r','kvm_amd')
        fin.callback(restore_kvm)
    if kvm and (MODULES/'kvm').exists():
        run('modprobe','-r','kvm')
        if not amd:
            fin.callback(run,'modprobe','kvm')
    for name, opts in [('cpuid_fault_emulation', []), ('artitux_kmod',['umip_global=0'])]:
        run('insmod', base/(name+'.ko'), *opts)
        fin.callback(unload, name)


def grant_save(directory, account):
    # Work on opened inodes only. Never follow a symlink or change linked files.
    if directory.name in ('.','..','') or directory.resolve().parent != Path('/userdata/saves/windows').resolve():
        raise RuntimeError('Destination SAVEDIR inattendue')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        mount = Path(os.fsdecode(re.sub(
            rb'\\([0-7]{3})', lambda m: bytes([int(m[1],8)]), os.fsencode(line.split()[4]))))
        if mount != directory and directory in mount.parents:
            raise RuntimeError(f'Montage imbriqué dans les sauvegardes : {mount}')
    with ExitStack() as fin:
        fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        fin.callback(os.close, fd)
        for _, _, files, parent in os.fwalk('.', dir_fd=fd, follow_symlinks=False):
            os.fchown(parent, account.pw_uid, account.pw_gid)
            for name in files:
                st = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                    raise RuntimeError(f'Entrée de sauvegarde inattendue : {name}')
                item = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                try:
                    current = os.fstat(item)
                    if current.st_ino != st.st_ino or current.st_dev != st.st_dev or current.st_nlink != 1:
                        raise RuntimeError('Sauvegarde modifiée pendant la préparation')
                    os.fchown(item, account.pw_uid, account.pw_gid)
                finally:
                    os.close(item)


def player(args):
    # All operations below, including handling the game's libraries and symlinks,
    # take place after the host supervisor has dropped uid, gid and supplementary groups.
    anchor, seed, game, runner, umu, rel, save, library, *argv = args
    if 'WINEPREFIX' in os.environ:
        base = Path(os.environ['WINEPREFIX'])
        pfx = base/'pfx'
        drive = pfx/'drive_c'/Path(game).name
        if not pfx.samefile(seed) or not drive.samefile(game):
            raise RuntimeError('Le préfixe de travail ou le dossier du jeu a changé')
        for meta in ('version', 'tracked_files', 'config_info', 'creation_sync_guard'):
            src = pfx/meta
            if src.is_file() and not src.is_symlink():
                shutil.copyfile(src, base/meta)
    else:
        home = Path.home()
        key = hashlib.sha256((anchor+'\0'+runner).encode()).hexdigest()[:20]
        base = home/'prefixes'/key
        base.parent.mkdir(exist_ok=True)
        name = Path(game).name
        # The gameview uses the basename of the game's directory in drive_c.
        reuse_prefix = base.exists()
        if not reuse_prefix:
            with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
                stage = Path(tmp)/'compat'
                pfx = stage/'pfx'
                def exclude(directory, names):
                    if Path(directory) == Path(seed):
                        # Batocera already consumed the launch configuration as root.
                        return {'pfx', 'dosdevices.bak', 'autorun.cmd'}
                    return {name} if Path(directory) == Path(seed)/'drive_c' else set()
                shutil.copytree(seed, pfx, symlinks=True, ignore=exclude)
                os.chmod(stage,0o700)
                for p in (pfx, pfx/'drive_c'):
                    os.chmod(p,0o700)
                (pfx/'drive_c'/name).symlink_to(game)
                for meta in ('version','tracked_files','config_info'):
                    src = pfx/meta
                    if src.is_file() and not src.is_symlink():
                        shutil.copyfile(src,stage/meta)
                stage.rename(base)
        pfx = base/'pfx'
        if base.is_symlink() or pfx.is_symlink() or (pfx/'drive_c').is_symlink():
            raise RuntimeError('Préfixe privé redirigé')
        drive = pfx/'drive_c'/name
        if not drive.is_symlink():
            raise RuntimeError('Vue du jeu absente dans le préfixe privé')
        if os.readlink(drive) != game:
            drive.unlink()
            drive.symlink_to(game)
        savedir = pfx/save
        target = Path('/userdata/saves/windows')/Path(anchor).stem
        if not savedir.is_symlink() or savedir.resolve() != target.resolve() or not os.access(target,os.W_OK):
            raise RuntimeError(f'SAVEDIR natif inaccessible en écriture : {savedir}')
        # A persistent private prefix can still contain links from an older
        # session. The outer isolation check only saw the materialized seed.
        if reuse_prefix:
            helper = HERE.parent/'overlay/umu-batocera/prefix-isolation.py'
            sp.run([sys.executable, '-I', helper, pfx, '--runners', Path(runner).parent,
                    '--selected-runner', runner], check=True)
    # Proton must be able to populate links from its own distribution. Remove
    # runner DLL symlinks in this private copy if Wine cannot see their targets.
    for arch, sub in [('x86_64','system32'),('i386','syswow64')]:
        for dll in (pfx/'drive_c/windows'/sub).glob('*.dll'):
            if dll.is_symlink():
                link = os.readlink(dll)
                # Batocera can regenerate host DXVK links on each mount. Proton
                # supplies these DLLs itself; clear only the private prefix copy.
                for folder in ('files','dist'):
                    dist = Path(runner)/folder
                    stock = dist/'share/default_pfx/drive_c/windows'/sub/dll.name
                    replacement = dist/'lib/wine'/f'{arch}-windows'/dll.name
                    if (link.startswith('/usr/wine/dxvk/') or
                        (link.startswith('/userdata/system/wine/custom/') and not dll.exists())):
                        if os.path.lexists(stock) and replacement.is_file():
                            dll.unlink()
                            break
    exe = drive/rel
    lib = (exe.parent/library).resolve(strict=True)
    if not lib.is_relative_to(drive.resolve()) or not lib.is_file():
        raise RuntimeError('Bibliothèque Artitux hors du jeu')
    runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    local_lib = runtime/'Artitux.so'
    shutil.copyfile(lib, local_lib)
    os.environ.update(WINEPREFIX=str(base), STEAM_COMPAT_DATA_PATH=str(base), PROTONPATH=runner)
    bridge = runpy.run_path(str(Path(runner)/'umu-batocera/umu-root-runner.py'))
    bridge['apply_cpu_affinity']()
    if not bridge['have_lzma']():
        bridge['prepare_runtime']()
    dist = next((Path(runner)/n for n in ('files','dist') if (Path(runner)/n/'lib').is_dir()),None)
    if dist:
        os.environ['LD_LIBRARY_PATH'] = f'{dist}/lib64:{dist}/lib'
    # The module accepts a single per-process request inherited across exec.
    vbs20 = os.environ.get('ARTITUX_VBS20') == '1'
    policy = 'umip xcr0' if vbs20 else 'umip'
    Path('/dev/artitux').write_text(policy + '\n')
    print(f'artitux_kmod_policy={policy}', flush=True)
    os.environ['LD_PRELOAD'] = str(local_lib)
    os.chdir(exe.parent)
    os.execv(sys.executable,[sys.executable,umu,str(exe),*argv])


def prepare_writable_prefix(seed, account):
    # Only the runner's disposable materialized copy may be handed to Wine.
    if seed.parent != Path('/userdata/system/umu/materialized-prefixes') or seed.resolve() != seed:
        raise ValueError('Préfixe de travail inattendu')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        mount = Path(os.fsdecode(re.sub(
            rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]), os.fsencode(line.split()[4]))))
        if mount == seed or seed in mount.parents:
            raise RuntimeError(f'Montage inattendu dans la copie du préfixe : {mount}')
    for _, _, files, parent in os.fwalk(seed, follow_symlinks=False):
        os.fchown(parent, account.pw_uid, account.pw_gid)
        for name in files:
            entry = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                continue
            fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
            try:
                current = os.fstat(fd)
                if stat.S_ISREG(current.st_mode) and current.st_nlink == 1 and os.path.samestat(entry,current):
                    os.fchown(fd, account.pw_uid, account.pw_gid)
            finally:
                os.close(fd)


def mounted_compatdata(fin, seed, game, account):
    native = Path(os.environ['WINEPREFIX'])/'pfx'
    if not native.samefile(seed) or not (native/'drive_c'/game.name).samefile(game):
        raise ValueError('Vue C: du runner indisponible')
    prepare_writable_prefix(seed, account)
    os.unshare(os.CLONE_NEWNS)
    run('mount', '--make-rprivate', '/')
    # Only metadata lives on tmpfs. The existing runner handles the return
    # of registry and saves from the materialized prefix to the source .wine or its native writable overlay.
    base = Path(tempfile.mkdtemp(dir=ROOT, prefix='compat-'))
    fin.callback(base.rmdir)
    run('mount','-t','tmpfs','-o',f'mode=0700,uid={account.pw_uid},gid={account.pw_gid},nodev,nosuid','tmpfs',base)
    fin.callback(run,'umount',base)
    (base/'pfx').mkdir()
    run('mount','--rbind',native,base/'pfx')
    fin.callback(run,'umount','-R',base/'pfx')
    return base


def native_savedir(seed, game, anchor):
    config = seed/'autorun.cmd'
    if not config.is_file():
        return ''
    lines = config.read_text(encoding='utf-8-sig',errors='replace').splitlines()
    value = next((line[8:].strip().strip('"') for line in lines if line.startswith('SAVEDIR=')), '')
    if not value:
        return ''
    relative = Path(value)
    if relative.parts[:1] == ('drive_c',) and '..' not in relative.parts:
        game_rel = Path('drive_c')/game.name
        path = game/relative.relative_to(game_rel) if relative.is_relative_to(game_rel) else seed/relative
        target = Path('/userdata/saves/windows')/Path(anchor).stem
        if path.is_symlink() and path.resolve() == target.resolve():
            return value
    print('Artitux : sauvegardes gérées dans le préfixe du runner', flush=True)
    return ''


def supervise(args, pipe, owner):
    import select
    anchor, seed, game, runner, umu, rel, library, *argv = args
    if Path(anchor).name != anchor or Path(anchor).stem in ('', '.', '..') or not anchor.lower().endswith(('.wsquashfs','.wine')):
        raise ValueError('Format Artitux inconnu')
    rel = Path(rel)
    if rel.is_absolute() or '..' in rel.parts or Path(library).is_absolute() or '..' in Path(library).parts:
        raise ValueError('EXE ou bibliothèque hors du jeu')
    save = native_savedir(Path(seed), Path(game), anchor)
    materialized = anchor.lower().endswith('.wine') or not save
    modules = modules_for_host()
    account = pwd.getpwnam('nobody')
    ROOT.mkdir(mode=0o755,exist_ok=True)
    if C.CDLL(None).prctl(36,1,0,0,0):
        raise RuntimeError('Subreaper indisponible')
    stopping = []
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
        signal.signal(sig, lambda *args: stopping.append(True))
    with ExitStack() as fin:
        lock = fin.enter_context(open(ROOT/'session.lock','a'))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        home = ROOT/'home'
        if not home.exists():
            home.mkdir(mode=0o700)
            os.chown(home,account.pw_uid,account.pw_gid)
        runtime = Path(tempfile.mkdtemp(dir='/tmp',prefix='umu-artitux-'))
        fin.callback(sp.run, ['/bin/rm','-rf','--',str(runtime)], user=account.pw_uid,
                     group=account.pw_gid, extra_groups=[], check=False)
        os.chown(runtime,account.pw_uid,account.pw_gid)
        if materialized:
            compat = mounted_compatdata(fin, Path(seed), Path(game), account)
        if save:
            grant_save(Path('/userdata/saves/windows')/Path(anchor).stem, account)
        autoriser_x11(fin)
        env = {k:v for k,v in os.environ.items() if k.startswith(('PROTON_','DXVK_','VKD3D_','MANGOHUD','SDL_')) or k in
               {'WINEDLLOVERRIDES','GAMEID','STORE','UMU_CPU_AFFINITY','LANG','WINEDEBUG'}}
        env.update(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(home), USER='nobody',LOGNAME='nobody',
                   DISPLAY=':0',XAUTHORITY='/dev/null',XDG_RUNTIME_DIR=str(runtime),PROTON_NO_NTSYNC='1')
        if os.environ.get('ARTITUX_VBS20') in ('0', '1'):
            env['ARTITUX_VBS20'] = os.environ['ARTITUX_VBS20']
        if Path(library).name == 'LinUwUx.so' and os.environ.get('LINUWUX_DEBUG') == '1':
            debug_log = home / f'linuwux-{runtime.name}.log'
            env.update(LINUWUX_DEBUG='1', LINUWUX_LOG=str(debug_log))
            print(f'linuwux_log={debug_log}', flush=True)
        if materialized:
            env['WINEPREFIX'] = str(compat)
        if Path('/run/pulse/native').is_socket():
            # The socket mountpoint stays in a root-owned, non-writable directory.
            audio = Path(tempfile.mkdtemp(prefix='umu-artitux-pulse-'))
            fin.callback(audio.rmdir)
            audio.chmod(0o755)
            sock = audio/'native'
            sock.touch()
            fin.callback(sock.unlink)
            run('mount','--bind','/run/pulse/native',sock)
            fin.callback(run,'umount',sock)
            env['PULSE_SERVER']='unix:'+str(sock)
            for cookie in ('/userdata/system/.config/pulse/cookie','/root/.config/pulse/cookie'):
                if Path(cookie).is_file():
                    # O_EXCL, before launching the game.
                    with open(runtime/'pulse.cookie','xb') as f:
                        f.write(Path(cookie).read_bytes())
                        os.fchown(f.fileno(),account.pw_uid,account.pw_gid)
                        os.fchmod(f.fileno(),0o600)
                    env['PULSE_COOKIE']=str(runtime/'pulse.cookie')
                    break
        kernel(fin, modules)
        flag = ROOT/f'stop-{owner}'
        flag.write_text('')
        fin.callback(flag.unlink,missing_ok=True)
        cmd = [sys.executable,'-I',__file__,'--player',anchor,seed,game,runner,umu,str(rel),save,library,*argv]
        proc = sp.Popen(cmd,env=env,user=account.pw_uid,group=account.pw_gid,extra_groups=[],start_new_session=True)
        fin.callback(shutdown,proc)
        while proc.poll() is None:
            if stopping or flag.stat().st_size or select.select([pipe],[],[],0.25)[0]:
                break
        if proc.returncode is not None:
            for _ in range(30):
                if not children():
                    break
                time.sleep(.1)
        return proc.returncode or 0


def main():
    if sys.argv[1:] == ['--check-host']:
        try:
            modules_for_host()
        except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as error:
            notify_failure(error)
            return 78
        return 0
    if sys.argv[1:2] == ['--player'] and os.getuid() != 0:
        return player(sys.argv[2:])
    if os.getuid() != 0:
        return 2
    owner = int(sys.argv[1])
    read, write = os.pipe()
    pid = os.fork()
    if pid:
        os.close(read)
        return os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])
    os.close(write)
    os.setsid()
    try:
        rc = supervise(sys.argv[2:], read, owner)
    except Exception as exc:
        notify_failure(exc)
        rc = 1
    os._exit(rc if rc >= 0 else 128-rc)


if __name__ == '__main__':
    sys.exit(main())
