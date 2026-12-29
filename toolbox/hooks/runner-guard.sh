#!/bin/bash
# Covers Batocera's preparation/wineboot and classic Wine as well as UMU.
set -u
[ "${2:-}" = windows ] || exit 0
ROOT=/userdata/system/wine/custom
STATE=/run/umu-batocera/guard-mounts
LOG=/userdata/system/logs/umu-runner/runner-guard.log
HELPER=/userdata/system/umu/toolbox/overlay/umu-batocera/prefix-isolation.py
mkdir -p "${STATE%/*}" "${LOG%/*}"
exec 9>"$STATE.lock"
flock -x 9 || exit 1
touch "$STATE"
if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 1048576 ]; then
    mv "$LOG" "$LOG.previous"
fi
log() { printf '%s %s\n' "$(date -Is)" "$*" >>"$LOG"; }
mounted() { findmnt -rn -M "$1" >/dev/null 2>&1; }
case "${1:-}" in
gameStart)
    # Keep ownership records after an interrupted launch: never stack binds.
    touch "$STATE"
    for r in "$ROOT"/*-UMU; do
        [ -d "$r" ] || continue
        if mounted "$r"; then
            opts="$(findmnt -rn -o OPTIONS -M "$r")"
            case ",$opts," in *,ro,*) continue;; esac
            log "ERROR existing writable mount: $r"; exit 1
        fi
        mount --bind "$r" "$r" 2>>"$LOG" || exit 1
        if ! mount -o remount,bind,ro "$r" 2>>"$LOG"; then
            umount "$r"; exit 1
        fi
        printf '%s\n' "$r" >>"$STATE"
        log "protected=$r rom=${5:-}"
    done
    # Detach old runner DLL links before classic Wine's prefix migration.
    rom="${5:-}"
    rom="${rom%/}"
    # Match batocera-wine's per-game -> system -> global selection, including
    # the legacy core fallback. Do not guess a runner from an old prefix link.
    selected=""
    if command -v batocera-settings-get >/dev/null 2>&1; then
        selected="$(batocera-settings-get "windows[\"${rom##*/}\"].wine-runner" windows.wine-runner global.wine-runner 2>/dev/null || true)"
        if [ -z "$selected" ] || [ "${selected,,}" = auto ]; then
            selected="$(batocera-settings-get "windows[\"${rom##*/}\"].core" windows.core global.core 2>/dev/null || true)"
        fi
    fi
    if [ "${selected,,}" = auto ]; then selected=""; fi
    isolation_args=()
    case "$selected" in
        ''|*/*|.|..) ;;
        *) if [ -d "$ROOT/$selected" ]; then
               isolation_args=(--selected-runner "$ROOT/$selected")
               log "isolation_selected_runner=$selected"
           fi ;;
    esac
    # Other runners may have bottles with the exact same game name.
    prefixes=("$rom")
    if [ "${#isolation_args[@]}" -ne 0 ] && [ -n "$rom" ]; then
        bottle="/userdata/system/wine-bottles/windows/$selected/${rom##*/}.wine"
        if [ ! -L "$bottle" ] && [ ! -L "${bottle%/*}" ]; then
            prefixes+=("$bottle")
        fi
    fi
    # With no explicit runner, the launcher resolves the choice later. Only
    # leave system links to the read-only UMU tree intact in that case. Never
    # infer the active bottle from the runner that created a link.
    case "${rom,,}" in
        *.pc|*.wine|*.wsquashfs|*.wtgz)
            if [ -z "$selected" ]; then
                isolation_args=(--defer-auto)
                log "isolation_modules_deferred_to_wrapper=auto"
            elif [[ "$selected" == *-UMU ]] && [ "${#isolation_args[@]}" -ne 0 ] &&
               [ ! -L "$ROOT/$selected" ] &&
               cmp -s "$HELPER" "$ROOT/$selected/umu-batocera/prefix-isolation.py" &&
               cmp -s "${HELPER%/*}/../bin/wine" "$ROOT/$selected/bin/wine"; then
                isolation_args+=(--defer-modules)
                log "isolation_modules_deferred_to_wrapper=$selected"
            fi ;;
    esac
    for prefix in "${prefixes[@]}"; do
        [ -n "$prefix" ] || continue
        [ -d "$prefix/drive_c/windows" ] || continue
        python3 "$HELPER" "$prefix" --runners "$ROOT" "${isolation_args[@]}" >>"$LOG" 2>&1 || { log "ERROR isolation=$prefix"; exit 1; }
    done
    ;;
gameStop)
    # Snapshot integrity before releasing the mounts, including classic games.
    while IFS= read -r r; do
        [ -d "$r" ] || continue
        if [ -s "$r/umu-batocera/integrity.sha256" ]; then
            (cd "$r" && sha256sum -c umu-batocera/integrity.sha256) >>"$LOG" 2>&1 || log "WARNING integrity=$r"
        fi
        if mounted "$r"; then
            umount "$r" 2>>"$LOG" || { log "WARNING guard kept active (busy): $r"; continue; }
        fi
        log "released=$r"
    done <"$STATE"
    temporary="$STATE.$$"
    : >"$temporary"
    while IFS= read -r r; do mounted "$r" && printf '%s\n' "$r" >>"$temporary"; done <"$STATE"
    mv "$temporary" "$STATE"
    ;;
esac
