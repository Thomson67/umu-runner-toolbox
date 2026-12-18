#!/bin/bash
# Linux integration exercise, explicitly run with bash tests/check-cache-mounts.sh
# Real bind mounts and OverlayFS. All mounts stay in a disposable user namespace.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "$#" -eq 0 ]; then
    work="$(mktemp -d)"
    trap 'rmdir "$work"' EXIT
    unshare --user --map-root-user --mount --pid --fork --mount-proc bash tests/check-cache-mounts.sh "$work"
    exit
fi
root="$1"
[ "$$" = 1 ] && [ -d "$root" ] && [ -z "$(ls -A "$root")" ] || exit 2
mount -t tmpfs -o size=1G tmpfs "$root"
runner="$root/userdata/system/wine/custom/GE-Proton11-16-UMU"
umu="$root/userdata/system/umu"
mkdir -p "$runner" "$umu/toolbox/config" "$root/run/wine" "$root/upper" "$root/work" "$root/lower"
cp -a toolbox/overlay/. "$runner/"
cp -a toolbox/scraper-assets "$umu/toolbox/"
for file in "$runner/bin/wine" "$runner/umu-batocera/"*.py; do
    sed -i -e "s|/userdata|$root/userdata|g" -e "s|/run/wine/|$root/run/wine/|g" \
        -e "s|/run/umu-batocera|$root/run/umu-batocera|g" \
        -e 's|/var/cache/ldconfig/ld.so.cache|/etc/ld.so.cache|g' "$file"
done
printf 'test proton\n' > "$runner/proton"
(cd "$runner" && sha256sum bin/wine umu-batocera/*.py >umu-batocera/integrity.sha256)
export SDL_VIDEODRIVER=dummy
export TESTROOT="$root"
export CACHE='drive_c/users/steamuser/AppData/Local/Un jeu/Shader Cache'
export CACHE2='drive_c/users/steamuser/AppData/Local/Temp'
cat > "$umu/umu-run" <<'PY'
import os, sys, time
from pathlib import Path
src = Path(os.environ['SOURCE_DIR'])
pfx = Path(os.environ['WINEPREFIX']) / 'pfx'
root = Path(os.environ['TESTROOT'])
assert Path(sys.argv[1]).samefile(src / 'drive_c/game/launch.exe')
assert Path.cwd().samefile(src / 'drive_c/game')
assert (pfx / 'drive_c/game/launch.exe').samefile(src / 'drive_c/game/launch.exe')
for key in ('CACHE','CACHE2'):
    rel = os.environ[key]
    assert (pfx / rel).samefile(src / rel) == (os.getenv('FULL') != '1'), (pfx, rel, src)
    assert (pfx / rel / 'old.dat').read_text() == 'original'
    (pfx / rel / 'new.dat').write_text('kept')
save = (pfx / os.environ['CACHE']).parent / 'profile.sav'
if os.getenv('INTERRUPT') == '1':
    save.write_text('from interrupted copy')
    (root / 'ready').touch()
    time.sleep(20)
if os.getenv('RESUME') == '1':
    assert save.read_text() == 'from interrupted copy'
save.write_text('updated')
(pfx / 'user.reg').write_text('new registry')
print('real-bind-test=success')
PY
seed() {
    mkdir -p "$1/$CACHE" "$1/$CACHE2" "$1/drive_c/windows" "$1/drive_c/game"
    printf 'CACHEDIR=%s;%s\r\n' "$CACHE" "$CACHE2" >"$1/autorun.cmd"
    echo x > "$1/drive_c/game/launch.exe"
    echo reg > "$1/system.reg"
    echo reg > "$1/user.reg"
    printf original > "$1/$CACHE/old.dat"
    printf original > "$1/$CACHE2/old.dat"
    echo first > "$1/$CACHE/../profile.sav"
}
show_log() { cat "$root"/userdata/system/logs/umu-runner/runner-*.log >&2; }
trap show_log ERR
launch() {
    (cd "$SOURCE_DIR/drive_c/game" && WINEPREFIX="$SOURCE_DIR" "$runner/bin/wine" "$SOURCE_DIR/drive_c/game/launch.exe")
    test "$(cat "$SOURCE_DIR/$CACHE/old.dat")" = original
    test "$(cat "$SOURCE_DIR/$CACHE/new.dat")" = kept
    test "$(cat "$SOURCE_DIR/$CACHE2/new.dat")" = kept
    test "$(cat "$SOURCE_DIR/$CACHE/../profile.sav")" = updated
    test "$(cat "$SOURCE_DIR/user.reg")" = "new registry"
    test -z "$(ls -A "$umu/materialized-prefixes")"
    if grep -F "$root/userdata/system/umu/" /proc/self/mountinfo; then
        echo 'Residual host mount' >&2
        return 1
    fi
    echo "PASS: $SOURCE_DIR full=${FULL:-0} direct=${UMU_DIRECT_GAME:-0} reuse=${RESUME:-0}"
}
export SOURCE_DIR="$root/My test.wine"
seed "$SOURCE_DIR"
mv "$SOURCE_DIR/autorun.cmd" "$root/autorun.cmd"
echo off >"$umu/toolbox/config/splash-mode"
FULL=1 launch
mv "$root/autorun.cmd" "$SOURCE_DIR/autorun.cmd"
echo always >"$umu/toolbox/config/splash-mode"
launch
echo auto >"$umu/toolbox/config/splash-mode"
UMU_DIRECT_GAME=1 launch
# Kill the whole group exactly while the game can write through both cache binds.
(cd "$SOURCE_DIR/drive_c/game" && exec setsid env INTERRUPT=1 WINEPREFIX="$SOURCE_DIR" "$runner/bin/wine" "$SOURCE_DIR/drive_c/game/launch.exe") &
owner=$!
for i in {1..120}; do [ ! -e "$root/ready" ] || break; sleep .05; done
test -e "$root/ready"
if grep -E '/AppData/Local/|/umu/gameviews/' /proc/self/mountinfo; then exit 1; fi
kill -KILL -- "-$owner"
wait "$owner" 2>/dev/null || true
RESUME=1 launch
grep -q 'runtime_reused_after_interruption=' "$root"/userdata/system/logs/umu-runner/runner-*.log
seed "$root/lower"
export SOURCE_DIR="$root/run/wine/My test.wsquashfs"
mkdir -p "$SOURCE_DIR"
mount -t overlay overlay -o lowerdir="$root/lower",upperdir="$root/upper",workdir="$root/work" "$SOURCE_DIR"
launch
UMU_DIRECT_GAME=1 launch
test ! -f "$root/lower/$CACHE/new.dat"
test -f "$root/upper/$CACHE/new.dat"
# A child deliberately invalidates its mount point. Refuse the launch and preserve data.
mkdir -p "$root/dst"
touch "$root/dst/nonempty"
if python3 -I - "$runner/umu-batocera/prefix-copy.py" "$root" <<'PY_PROBE'
import runpy, sys
from pathlib import Path
api = runpy.run_path(sys.argv[1])
root = Path(sys.argv[2])
try:
    api['bind'](api['private_namespace'](), root / 'lower', root / 'dst')
except ValueError as exc:
    if 'nonempty' in str(exc):
        sys.exit(0)
    raise
sys.exit(1)
PY_PROBE
then
    test -f "$root/dst/nonempty"
else
    exit 1
fi
grep -hE 'splash_|real-bind-test|runtime_reused|stale_adapter' "$root"/userdata/system/logs/umu-runner/runner-*.log
