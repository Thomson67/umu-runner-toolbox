#!/bin/bash
set -u

TOOLBOX_VERSION="0.15.0-test1"
INTEGRATION_VERSION="3.12.0-test1"
ROOT="/userdata/system/umu/toolbox"
OVERLAY="$ROOT/overlay"
CUSTOM_DIR="/userdata/system/wine/custom"
UMU_DIR="/userdata/system/umu"
UMU_RUN="$UMU_DIR/umu-run"
UMU_BACKUP="$UMU_DIR/backups"
LOG_DIR="/userdata/system/logs/umu-toolbox"
PORTS="/userdata/roms/ports"
PORT="$PORTS/UMU Runner Toolbox.sh"
PORT_KEYS="$PORTS/UMU Runner Toolbox.sh.keys"
OLD_ROOT="/userdata/system/umu-runner-toolbox"
RUNNER_STAGING_ROOT="$ROOT/staging"
GAMEID_OVERRIDES="$ROOT/config/gameid-overrides.csv"
WINDOWS_GAMELIST="/userdata/roms/windows/gamelist.xml"
RUNNER_LOG_DIR="/userdata/system/logs/umu-runner"
LANGUAGE_FILE="$ROOT/config/language"
TOOLBOX_LANGUAGE="fr"

load_language() {
    local saved=""
    [ -s "$LANGUAGE_FILE" ] && saved="$(tr -d '\r\n[:space:]' < "$LANGUAGE_FILE" 2>/dev/null || true)"
    case "$saved" in
        en|fr) TOOLBOX_LANGUAGE="$saved" ;;
        *) TOOLBOX_LANGUAGE="fr" ;;
    esac
}

save_language() {
    mkdir -p "$(dirname "$LANGUAGE_FILE")"
    printf '%s\n' "$TOOLBOX_LANGUAGE" > "$LANGUAGE_FILE"
}

ui() {
    i18n "$@"
}

load_language

load_i18n() {
    local catalog="$ROOT/lang/$TOOLBOX_LANGUAGE.sh"
    declare -gA I18N=()
    if [ -r "$catalog" ]; then
        # Translation catalogs contain data only: one associative array.
        # shellcheck disable=SC1090
        source "$catalog"
    fi
}

i18n() {
    local key="$1" fmt
    shift || true
    fmt="${I18N[$key]-}"
    if [ -z "$fmt" ]; then
        printf '[missing translation: %s]' "$key"
        log "i18n_missing key=$key language=$TOOLBOX_LANGUAGE"
        return 1
    fi
    printf "$fmt" "$@"
}

load_i18n

GE_REPO="GloriousEggroll/proton-ge-custom"
GDK_REPO="Weather-OS/GDK-Proton"
GDK_CUSTOM_REPO="LukasPAH/GDK-Proton-Custom"
CACHY_REPO="CachyOS/proton-cachyos"
EM_REPO="BananaWorks07/Proton"
DW_REPO="dawn-winery/dwproton-mirror"
UMU_REPO="Open-Wine-Components/umu-launcher"
TOOLBOX_REPO="Thomson67/umu-runner-toolbox"
TOOLBOX_BRANCH="main"

# GE-Proton10-30..10-34 were previously blocked while compressed Batocera
# prefixes were passed directly to Proton as OverlayFS. Integration v3.8 keeps
# Proton's PFX on a real filesystem, so no GE 10-3x blacklist is required.
ge_tag_blocked() {
    return 1
}

mkdir -p "$CUSTOM_DIR" "$UMU_DIR" "$UMU_BACKUP" "$LOG_DIR" "$RUNNER_STAGING_ROOT"

LOG="$LOG_DIR/toolbox-$(date '+%Y%m%d-%H%M%S').log"
touch "$LOG"

log() {
    printf '%s\n' "$*" >> "$LOG"
}

rotate_log_dir() {
    local dir="$1" keep="${2:-20}" max_days="${3:-30}" current="${4:-}"
    local deleted=0 f
    mkdir -p "$dir"
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        [ -n "$current" ] && [ "$f" = "$current" ] && continue
        rm -f -- "$f" 2>/dev/null && deleted=$((deleted+1))
    done < <(find "$dir" -mindepth 1 -maxdepth 1 -type f -name '*.log' -mtime "+$max_days" -print 2>/dev/null)
    local files=()
    while IFS= read -r f; do [ -n "$f" ] && files+=("$f"); done < <(find "$dir" -mindepth 1 -maxdepth 1 -type f -name '*.log' -printf '%T@ %p\n' 2>/dev/null | sort -nr | sed 's/^[^ ]* //')
    local i
    for ((i=keep; i<${#files[@]}; i++)); do
        f="${files[$i]}"
        [ -n "$current" ] && [ "$f" = "$current" ] && continue
        rm -f -- "$f" 2>/dev/null && deleted=$((deleted+1))
    done
    printf '%s' "$deleted"
}
rotate_umu_logs() {
    local tb rb
    tb="$(rotate_log_dir "$LOG_DIR" 20 30 "$LOG")"
    rb="$(rotate_log_dir "$RUNNER_LOG_DIR" 20 30)"
    log "log_rotation toolbox_deleted=$tb runner_deleted=$rb max_count=20 max_age=30d"
}
rotate_umu_logs


# Fit Dialog windows to the current terminal while preserving desktop sizes.
# Only defined when the real Dialog executable is available.
if type -P dialog >/dev/null 2>&1; then
dialog() {
    local -a args=("$@")
    local cols lines index widget h w limit max_h max_w list_h
    cols="$(tput cols 2>/dev/null || true)"
    lines="$(tput lines 2>/dev/null || true)"
    if [[ ! "$cols" =~ ^[0-9]+$ || ! "$lines" =~ ^[0-9]+$ ]]; then
        command dialog "$@"
        return $?
    fi
    max_w=$((cols - 4))
    max_h=$((lines - 2))
    # Too small even for Dialog: let it report its own error.
    if ((max_w < 24 || max_h < 8)); then
        command dialog "$@"
        return $?
    fi
    for ((index=0; index<${#args[@]}; index++)); do
        widget="${args[index]}"
        case "$widget" in
            --msgbox|--yesno|--inputbox|--passwordbox|--menu|--checklist|--radiolist|--textbox|--tailbox|--dselect|--fselect|--infobox|--gauge)
                # Dialog widget syntax: option, text/path, height, width.
                ((index+3 < ${#args[@]})) || break
                h="${args[index+2]}"
                w="${args[index+3]}"
                [[ "$h" =~ ^[0-9]+$ && "$w" =~ ^[0-9]+$ ]] || break
                ((h > max_h)) && args[index+2]="$max_h"
                ((w > max_w)) && args[index+3]="$max_w"
                case "$widget" in
                    --menu|--checklist|--radiolist)
                        list_h="${args[index+4]:-}"
                        if [[ "$list_h" =~ ^[0-9]+$ ]]; then
                            limit=$((${args[index+2]} - 7))
                            ((limit < 1)) && limit=1
                            ((list_h > limit)) && args[index+4]="$limit"
                        fi
                        ;;
                esac
                break
                ;;
        esac
    done
    command dialog "${args[@]}"
}
fi

pause() {
    printf '\n%s' "$(ui press_enter)"
    read -r _
}

msg() {
    local title="$1"
    local text="$2"
    if [ "${UMU_TOOLBOX_SYNC_QUIET:-0}" = 1 ]; then
        printf '%s\n%b\n' "$title" "$text"
        return 0
    fi
    if command -v dialog >/dev/null 2>&1; then
        dialog --ok-label "$(i18n accept)" --title "$title" --msgbox "$text" 22 92
    else
        clear
        echo "==== $title ===="
        echo
        printf '%b\n' "$text"
        pause
    fi
}

yesno() {
    local title="$1"
    local text="$2"
    if command -v dialog >/dev/null 2>&1; then
        dialog --yes-label "$(i18n yes)" --no-label "$(i18n no)" --title "$title" --yesno "$text" 20 92
        return $?
    fi
    clear
    echo "==== $title ===="
    echo
    printf '%b\n' "$text"
    echo
    printf "%s" "$(ui continue_prompt)"
    read -r ans
    case "$ans" in y|Y|o|O|oui|OUI|yes|YES) return 0 ;; *) return 1 ;; esac
}

menu_choice() {
    local title="$1"
    shift
    local description="$(ui choose_action)"
    if [ "${1:-}" = --description ]; then
        description="$2"
        shift 2
    fi
    local raw=("$@") translated=() i=0 label_idx
    while [ "$i" -lt "${#raw[@]}" ]; do
        label_idx=$((i + 1))
        translated+=("${raw[$i]}" "${raw[$label_idx]}")
        i=$((i + 2))
    done
    if command -v dialog >/dev/null 2>&1; then
        set -- "${translated[@]}"
        dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$title" --cr-wrap --menu "$description" 26 96 15 "$@"
    else
        {
            clear
            echo "==== $title ===="
            printf '\n%b\n\n' "$description"
            local args=("$@")
            local i=0
            local label_idx
            while [ "$i" -lt "${#args[@]}" ]; do
                label_idx=$((i + 1))
                printf '%s) %s\n' "${args[$i]}" "${args[$label_idx]}"
                i=$((i + 2))
            done
            echo
            printf "%s" "$(i18n choice_prompt)"
        } >&2
        read -r choice || return 1
        printf '%s' "$choice"
    fi
}

input_box() {
    local title="$1"
    local prompt="$2"
    local initial="${3-}"
    if command -v dialog >/dev/null 2>&1; then
        dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$title" --inputbox "$prompt" 12 90 "$initial"
    else
        clear
        echo "==== $title ===="
        echo
        echo "$prompt"
        printf "> "
        read -r value
        printf '%s' "${value:-$initial}"
    fi
}

require_net() {
    if ! curl -fsS --connect-timeout 8 https://api.github.com/ >/dev/null 2>&1; then
        msg "$(ui connection_required)" "$(ui github_unreachable)"
        return 1
    fi
    return 0
}

root_bridge() {
    printf '%s' "$OVERLAY/umu-batocera/umu-root-runner.py"
}

umu_run_works() {
    [ -s "$UMU_RUN" ] || return 1
    [ -x "$UMU_RUN" ] || return 1
    python3 "$(root_bridge)" "$UMU_RUN" --version >/dev/null 2>&1
}

umu_version() {
    if [ ! -s "$UMU_RUN" ]; then
        printf 'non installe'
        return
    fi
    python3 "$(root_bridge)" "$UMU_RUN" --version 2>/dev/null | head -n1 | sed 's/^umu-launcher version //' || printf 'inconnue'
}

installed_runners() {
    find "$CUSTOM_DIR" -mindepth 1 -maxdepth 1 -type d \
        \( -name 'GE-Proton*-UMU' -o -name 'GDK-Proton*-UMU' -o -name 'Proton-CachyOS-*-UMU' -o -name 'proton-EM-*-UMU' -o -name 'dwproton-*-UMU' -o -name 'Wine-Vanilla-*-UMU' -o -name 'Wine-TKG-*-UMU' \) -printf '%f\n' 2>/dev/null | sort -V
}


runner_info_dir() {
    printf '%s' "$1/umu-batocera"
}

runner_manifest_path() {
    printf '%s' "$(runner_info_dir "$1")/integrity.sha256"
}

runner_state_path() {
    printf '%s' "$(runner_info_dir "$1")/runner-info"
}

manifest_files() {
    local r="$1"
    local p
    for p in \
        proton \
        bin/wine \
        bin/wine64 \
        bin/wineserver \
        umu-batocera/umu-root-runner.py \
        umu-batocera/prefix-isolation.py \
        umu-batocera/runtime-prefix.py \
        umu-batocera/prefix-copy.py \
        umu-batocera/direct-save.py \
        umu-batocera/wine-entry.py \
        umu-batocera/umu-splash.py \
        umu-batocera/umu-gameid-resolver.py \
        umu-batocera/data/umu-database.csv \
        files/bin/wine \
        files/bin/wineserver \
        files/lib/wine/x86_64-unix/ntdll.so \
        files/lib/wine/x86_64-unix/win32u.so \
        files/lib/wine/i386-unix/ntdll.so \
        files/lib/wine/i386-unix/win32u.so \
        files/lib/wine/x86_64-windows/ntdll.dll \
        files/lib/wine/x86_64-windows/win32u.dll \
        files/lib/wine/x86_64-windows/shell32.dll \
        files/lib/wine/x86_64-windows/kernel32.dll \
        files/lib/wine/x86_64-windows/advapi32.dll \
        files/lib/wine/x86_64-windows/combase.dll \
        files/lib/wine/x86_64-windows/dinput8.dll \
        files/lib/wine/i386-windows/ntdll.dll \
        files/lib/wine/i386-windows/win32u.dll \
        files/lib/wine/i386-windows/shell32.dll \
        files/lib/wine/i386-windows/kernel32.dll \
        files/lib/wine/i386-windows/advapi32.dll \
        files/lib/wine/i386-windows/combase.dll \
        files/lib/wine/i386-windows/dinput8.dll
    do
        [ -f "$r/$p" ] && printf '%s\n' "$p"
    done
    case "${r##*/}" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
            # Include the UMU dispatch manifest, release provenance and both
            # graphics ABIs, plus Wine builds using the lib64 layout.
            for p in "$r"/{toolmanifest.vdf,wine-components.json} \
                     "$r"/files/bin/{wine64,wineboot,wine-preloader,wine64-preloader} \
                     "$r"/files/lib64/wine/x86_64-unix/{ntdll,win32u}.so \
                     "$r"/files/lib64/wine/x86_64-windows/{ntdll,win32u,shell32,kernel32,advapi32,combase,dinput8}.dll \
                     "$r"/files/lib{,64}/wine/*-windows/{wineboot.exe,winevulkan.dll} \
                     "$r"/files/lib{,64}/wine/*-unix/winevulkan.so \
                     "$r"/graphics/{dxvk,vkd3d-proton}/{x32,x64}/*.dll; do
                [ -f "$p" ] && printf '%s\n' "${p#"$r/"}"
            done ;;
    esac
}

write_manifest() {
    local r="$1" m tmp
    m="$(runner_manifest_path "$r")"
    [ ! -L "$r/umu-batocera" ] && [ ! -L "$m" ] || return 1
    case "${r##*/}" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU) wine_layout_ok "$r" || return 1 ;;
    esac
    mkdir -p "$(dirname "$m")" || return 1
    tmp="$(mktemp "$m.tmp.XXXXXX")" || return 1
    local -a paths=()
    mapfile -t paths < <(manifest_files "$r")
    if [ "${#paths[@]}" -eq 0 ] || ! (cd "$r" && sha256sum -- "${paths[@]}") > "$tmp"; then
        rm -f "$tmp"
        return 1
    fi
    if [ ! -s "$tmp" ] || ! chmod 644 "$tmp" || ! mv -fT "$tmp" "$m"; then
        rm -f "$tmp"
        return 1
    fi
}

verify_runner_manifest() {
    local r="$1"
    local m
    m="$(runner_manifest_path "$r")"
    if [ ! -s "$m" ]; then
        return 2
    fi
    case "${r##*/}" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
            [ ! -L "$m" ] && wine_layout_ok "$r" || return 1
            # A shortened reference must never be treated as a healthy install.
            [ "$(manifest_files "$r" | LC_ALL=C sort)" = "$(cut -c67- "$m" | LC_ALL=C sort)" ] || return 1 ;;
    esac
    (cd "$r" && sha256sum -c "$(realpath "$m" 2>/dev/null || printf '%s' "$m")" >/dev/null 2>&1)
}

runner_integrity_label() {
    local r="$1"
    if [ ! -s "$(runner_manifest_path "$r")" ]; then
        printf 'NON MANAGE'
        return
    fi
    if verify_runner_manifest "$r"; then
        printf 'PROTEGE / OK'
    else
        printf 'MODIFIE'
    fi
}

integrity_label_i18n() {
    local label
    label="$(runner_integrity_label "$1")"
    case "$label" in
        "PROTEGE / OK"|OK|"PROTECTED / OK") i18n integrity_ok ;;
        MODIFIE|MODIFIED) i18n integrity_modified ;;
        "NON MANAGE"|"NON GERE"|UNMANAGED) i18n integrity_unmanaged ;;
        ABSENT|MISSING) i18n integrity_missing ;;
        *) i18n integrity_unknown ;;
    esac
}

protect_runner() {
    local runners choice r state
    runners="$(installed_runners)"
    if [ -z "$runners" ]; then
        msg "$(i18n create_reference)" "$(i18n export_none)"
        return
    fi

    local opts=()
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        state="$(runner_integrity_label "$CUSTOM_DIR/$r")"
        opts+=("$r" "$state")
    done <<< "$runners"

    if command -v dialog >/dev/null 2>&1; then
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n reference_dialog_title)" \
            --menu "$(i18n reference_dialog_desc)" \
            22 90 14 "${opts[@]}")" || return
    else
        clear; printf '%s\n' "$runners"; echo; printf "%s" "$(i18n runner_prompt)"; read -r choice
    fi
    [ -n "$choice" ] || return
    r="$CUSTOM_DIR/$choice"

    if [ -s "$(runner_manifest_path "$r")" ]; then
        msg "$(i18n reference_locked)" "$(i18n reference_locked_body "$choice")"
        return
    fi

    case "$choice" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
            msg "$(i18n reference_locked)" "$(i18n wine_reference_missing "$choice")"
            return 1 ;;
    esac
    if ! write_manifest "$r"; then
        msg "$(i18n error)" "$(i18n reference_manifest_failed "$choice")"
        return
    fi
    mkdir -p "$(runner_info_dir "$r")"
    local family runner_name
    runner_name="${choice%-UMU}"
    case "$choice" in
        GE-Proton*-UMU) family="GE-Proton" ;;
        GDK-Proton*-UMU) family="GDK-Proton" ;;
        Proton-CachyOS-*-UMU) family="Proton-CachyOS" ;;
        proton-EM-*-UMU) family="Proton-EM" ;;
        dwproton-*-UMU) family="DW-Proton" ;;
        *) family="Proton" ;;
    esac
    cat > "$(runner_state_path "$r")" <<EOF
RUNNER=$runner_name
RUNNER_FAMILY=$family
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
STATUS=validated
VALIDATED_AT=$(date -Is 2>/dev/null || date)
EOF
    msg "$(i18n reference_created)" "$(i18n reference_created_body "$choice")"
}


show_status() {
    local uv runtime runners rr rr_state
    uv="$(umu_version)"
    if find "$UMU_DIR/home/.local/share/umu" -maxdepth 1 -type d -name 'steamrt*' -print -quit 2>/dev/null | grep -q .; then
        runtime="$(i18n runtime_present)"
    else
        runtime="$(i18n runtime_missing_lazy)"
    fi
    runners=""
    while IFS= read -r rr; do
        [ -n "$rr" ] || continue
        rr_state="$(integrity_label_i18n "$CUSTOM_DIR/$rr")"
        runners="${runners}${rr}  [${rr_state}]\\n"
    done <<< "$(installed_runners)"
    [ -n "$runners" ] || runners="$(i18n none_parenthesized)"

    msg "$(i18n status_title)" "$(i18n status_body "$TOOLBOX_VERSION" "$INTEGRATION_VERSION" "$uv" "$runtime" "$runners" "$LOG_DIR")"
}

# Current UMU releases publish the SHA-256 of the entire zipapp tarball
# via the GitHub asset API. Older releases shipped a separate SHA-512.
verify_umu_archive() {
    local json="$1" asset="$2" archive="$3" checksum="$4" digest
    digest="$(python3 -I - "$json" "$asset" <<'PYDIGEST'
import json, sys
with open(sys.argv[1]) as f:
    release = json.load(f)
entry, = (a for a in release["assets"] if a.get("browser_download_url") == sys.argv[2])
print(entry.get("digest") or "")
PYDIGEST
)" || return 1
    if [ -z "$digest" ]; then
        [ -n "$checksum" ] && return 0
    elif [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]] &&
         printf '%s  %s\n' "${digest#sha256:}" "$archive" | sha256sum -c - >>"$LOG" 2>&1; then
        log "umu_zipapp_verified=$digest"
        return 0
    fi
    log "umu_zipapp=verification_failed"
    return 1
}

install_umu_if_missing() {
    if [ -s "$UMU_RUN" ] && [ -x "$UMU_RUN" ] && umu_run_works; then
        if [ ! -L "$UMU_DIR/umu_run.py" ]; then
            rm -f "$UMU_DIR/umu_run.py"
            ln -s umu-run "$UMU_DIR/umu_run.py"
        fi
        return 0
    fi

    require_net || return 1
    clear
    echo "UMU n'est pas installe correctement."
    echo "Installation automatique de la derniere release officielle..."

    local tmp json tag asset checksum newrun
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/umu-install.XXXXXX")"
    json="$tmp/release.json"
    if ! curl -fsSL --max-time 30 "https://api.github.com/repos/$UMU_REPO/releases/latest" -o "$json"; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_impossible)" "$(i18n umu_release_fetch_failed)"
        return 1
    fi

    tag="$(python3 - "$json" <<'PY2'
import json,sys
d=json.load(open(sys.argv[1]))
print(d.get('tag_name',''))
PY2
)"
    asset="$(python3 - "$json" <<'PY2'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get('assets',[]):
    u=a.get('browser_download_url','')
    if u.endswith('zipapp.tar'):
        print(u); break
PY2
)"
    checksum="$(python3 - "$json" <<'PY2'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get('assets',[]):
    u=a.get('browser_download_url','')
    if u.endswith('umu-run.sha512sum'):
        print(u); break
PY2
)"
    if [ -z "$tag" ] || [ -z "$asset" ]; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_impossible)" "$(i18n umu_zipapp_missing)"
        return 1
    fi
    if ! curl -fL --progress-bar "$asset" -o "$tmp/umu-launcher.tar"; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_failed)" "$(i18n umu_download_failed "$tag")"
        return 1
    fi
    if ! verify_umu_archive "$json" "$asset" "$tmp/umu-launcher.tar" "$checksum"; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_zipapp_unverified)"
        return 1
    fi
    mkdir -p "$tmp/extracted"
    if ! tar -xf "$tmp/umu-launcher.tar" -C "$tmp/extracted"; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_impossible)" "$(i18n umu_extract_version_failed "$tag")"
        return 1
    fi
    newrun="$(find "$tmp/extracted" -type f -name umu-run -print -quit)"
    if [ -z "$newrun" ] || [ ! -s "$newrun" ]; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_impossible)" "$(i18n umu_run_version_missing "$tag")"
        return 1
    fi
    if [ -n "$checksum" ]; then
        if ! curl -fsSL "$checksum" -o "$tmp/umu-run.sha512sum"; then
            rm -rf "$tmp"
            msg "$(i18n umu_install_failed)" "$(i18n umu_checksum_download_failed)"
            return 1
        fi
        cp "$newrun" "$tmp/umu-run"
        if ! (cd "$tmp" && sha512sum -c umu-run.sha512sum >>"$LOG" 2>&1); then
            rm -rf "$tmp"
            msg "$(i18n umu_install_failed)" "$(i18n umu_checksum_invalid)"
            return 1
        fi
        echo "$(i18n checksum_verified)"
    fi
    if ! python3 "$(root_bridge)" "$newrun" --version >/dev/null 2>&1; then
        rm -rf "$tmp"
        msg "$(i18n umu_install_impossible)" "$(i18n umu_exec_test_failed)"
        return 1
    fi

    mkdir -p "$UMU_BACKUP"
    if [ -s "$UMU_RUN" ]; then
        cp -a "$UMU_RUN" "$UMU_BACKUP/umu-run-broken-$(date '+%Y%m%d-%H%M%S')"
    fi
    cp -a "$newrun" "$UMU_RUN"
    chmod +x "$UMU_RUN"
    rm -f "$UMU_DIR/umu_run.py"
    ln -s umu-run "$UMU_DIR/umu_run.py"
    printf '%s\n' "$tag" > "$UMU_DIR/.umu_version"
    rm -rf "$tmp"
    log "UMU installed automatically: $tag"
    return 0
}

ensure_umu_for_runner() {
    if install_umu_if_missing; then
        return 0
    fi
    msg "$(i18n runner_install_cancelled)" "$(i18n umu_required_runner)"
    return 1
}

prepare_runtime_for_runner() {
    local runner="$1"
    [ -s "$runner/toolmanifest.vdf" ] || { log "runtime_bootstrap=skipped runner=$runner reason=no-toolmanifest"; return 0; }
    echo "$(i18n steamrt_prepare)"
    HOME="$UMU_DIR/home" XDG_CACHE_HOME="$UMU_DIR/cache" PROTONPATH="$runner" python3 "$(root_bridge)" "$UMU_RUN" --prepare-runtime
    local rc=$?
    if [ "$rc" -ne 0 ]; then
        log "runtime_bootstrap=failed runner=$runner rc=$rc"
        msg "$(i18n steamrt_title)" "$(i18n steamrt_failed)"
        return "$rc"
    fi
    log "runtime_bootstrap=ok runner=$runner"
    return 0
}

fetch_latest_umu_json() {
    curl -fsSL --max-time 20 "https://api.github.com/repos/$UMU_REPO/releases/latest"
}

update_umu() {
    require_net || return

    clear
    echo "$(i18n checking_latest_umu)"
    log "UMU update started"

    local json tag asset checksum tmp oldver
    tmp="$(mktemp -d)"
    json="$tmp/release.json"

    if ! fetch_latest_umu_json > "$json"; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_release_info_failed)"
        return
    fi

    tag="$(python3 - "$json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
print(d.get("tag_name",""))
PY
)"
    asset="$(python3 - "$json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get("assets",[]):
    u=a.get("browser_download_url","")
    if u.endswith("zipapp.tar"):
        print(u); break
PY
)"
    checksum="$(python3 - "$json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get("assets",[]):
    u=a.get("browser_download_url","")
    if u.endswith("umu-run.sha512sum"):
        print(u); break
PY
)"

    if [ -z "$tag" ] || [ -z "$asset" ]; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_release_asset_invalid)"
        return
    fi

    oldver="$(umu_version)"
    if [ "${oldver%% *}" = "$tag" ]; then
        rm -rf "$tmp"
        msg "UMU" "$(i18n umu_already_installed "$tag")"
        return
    fi

    if ! yesno "$(i18n umu_update)" "$(i18n umu_update_prompt "$oldver" "$tag" "$tag")"; then
        rm -rf "$tmp"
        return
    fi

    clear
    echo "Telechargement UMU $tag..."
    if ! curl -fL --progress-bar "$asset" -o "$tmp/umu-launcher.tar"; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n download_failed_simple)"
        return
    fi

    if ! verify_umu_archive "$json" "$asset" "$tmp/umu-launcher.tar" "$checksum"; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_zipapp_unverified)"
        return
    fi
    mkdir -p "$tmp/extracted"
    if ! tar -xf "$tmp/umu-launcher.tar" -C "$tmp/extracted"; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n archive_extract_failed)"
        return
    fi

    local newrun
    newrun="$(find "$tmp/extracted" -type f -name umu-run | head -n1)"
    if [ -z "$newrun" ] || [ ! -s "$newrun" ]; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_archive_missing)"
        return
    fi

    if [ -n "$checksum" ]; then
        echo "$(i18n verify_sha512)"
        if ! curl -fsSL "$checksum" -o "$tmp/umu-run.sha512sum"; then
            rm -rf "$tmp"
            msg "$(i18n umu_error)" "$(i18n checksum_download_failed)"
            return
        fi
        # The upstream checksum is for a file named umu-run.
        cp "$newrun" "$tmp/umu-run"
        if ! (cd "$tmp" && sha512sum -c umu-run.sha512sum >>"$LOG" 2>&1); then
            rm -rf "$tmp"
            msg "$(i18n umu_error)" "$(i18n umu_checksum_invalid)"
            return
        fi
        echo "$(i18n checksum_verified)"
    fi

    if ! python3 "$(root_bridge)" "$newrun" --version >/dev/null 2>&1; then
        rm -rf "$tmp"
        msg "$(i18n umu_error)" "$(i18n umu_exec_test_failed)"
        return 1
    fi
    mkdir -p "$UMU_BACKUP"
    if [ -s "$UMU_RUN" ]; then
        local safeold
        safeold="$(printf '%s' "$oldver" | tr -c 'A-Za-z0-9._-' '_')"
        cp -a "$UMU_RUN" "$UMU_BACKUP/umu-run-${safeold}-$(date '+%Y%m%d-%H%M%S')"
    fi

    cp -a "$newrun" "$UMU_RUN"
    chmod +x "$UMU_RUN"
    rm -f "$UMU_DIR/umu_run.py"
    ln -s umu-run "$UMU_DIR/umu_run.py"
    echo "$tag" > "$UMU_DIR/.umu_version"

    rm -rf "$tmp"
    log "UMU updated to $tag"
    msg "$(i18n umu_updated_title)" "$(i18n umu_updated_body "$tag" "$UMU_BACKUP")"
}

rollback_umu() {
    local files count
    files="$(find "$UMU_BACKUP" -maxdepth 1 -type f -name 'umu-run-*' -printf '%f\n' 2>/dev/null | sort -r)"
    if [ -z "$files" ]; then
        msg "Rollback UMU" "$(i18n umu_backup_none)"
        return
    fi

    local opts=()
    while IFS= read -r f; do
        [ -n "$f" ] && opts+=("$f" "$f")
    done <<< "$files"

    local choice
    if command -v dialog >/dev/null 2>&1; then
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n rollback_umu)" --menu "$(i18n rollback_choose)" 20 90 12 "${opts[@]}")" || return
    else
        clear
        echo "$files"
        echo
        printf "%s" "$(i18n rollback_name_prompt)"
        read -r choice
    fi
    [ -n "$choice" ] || return

    if yesno "$(i18n rollback_umu)" "$(i18n rollback_restore "$choice")"; then
        cp -a "$UMU_BACKUP/$choice" "$UMU_RUN"
        chmod +x "$UMU_RUN"
        rm -f "$UMU_DIR/umu_run.py"
        ln -s umu-run "$UMU_DIR/umu_run.py"
        msg "Rollback UMU" "$(i18n umu_backup_restored "$(umu_version)")"
    fi
}

fetch_ge_releases() {
    local out="$1"
    : > "$out"
    local page tmp count
    for page in 1 2 3 4 5; do
        tmp="${out}.page${page}"
        if ! curl -fsSL --max-time 25 \
            "https://api.github.com/repos/$GE_REPO/releases?per_page=100&page=$page" \
            -o "$tmp"; then
            rm -f "${out}.page"*
            return 1
        fi
        count="$(python3 - "$tmp" <<'PY'
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    print(len(d) if isinstance(d,list) else 0)
except Exception:
    print(0)
PY
)"
        cat "$tmp" >> "$out"
        printf '\n' >> "$out"
        rm -f "$tmp"
        [ "${count:-0}" -lt 100 ] && break
    done
    return 0
}

build_ge_menu() {
    local pages="$1"
    local menu="$2"
    python3 - "$pages" > "$menu" <<'PY'
import json,sys,re
path=sys.argv[1]
releases=[]
text=open(path,encoding="utf-8").read()
dec=json.JSONDecoder()
i=0
while i < len(text):
    while i < len(text) and text[i].isspace():
        i+=1
    if i>=len(text):
        break
    try:
        obj,j=dec.raw_decode(text,i)
    except Exception:
        break
    if isinstance(obj,list):
        releases.extend(obj)
    i=j

def select_assets(rel, tag):
    assets=rel.get("assets",[])
    by_name={a.get("name",""):a.get("browser_download_url","") for a in assets}

    # New GE releases (notably 11-4/11-5) publish architecture-specific x86_64
    # archives. Prefer these so Batocera x86_64 never receives aarch64.
    tar_candidates=[
        f"{tag}-x86_64.tar.gz",
        f"{tag}.tar.gz",
    ]
    sum_candidates=[
        f"{tag}-x86_64.sha512sum",
        f"{tag}.sha512sum",
    ]

    tarurl=next((by_name[n] for n in tar_candidates if by_name.get(n)), "")
    sumurl=next((by_name[n] for n in sum_candidates if by_name.get(n)), "")

    # Fallback on URLs, while explicitly excluding aarch64.
    if not tarurl:
        for a in assets:
            name=a.get("name","")
            u=a.get("browser_download_url","")
            if "aarch64" in name.lower():
                continue
            if re.search(rf"/{re.escape(tag)}(?:-x86_64)?\.tar\.gz$",u):
                tarurl=u
                break
    if not sumurl:
        for a in assets:
            name=a.get("name","")
            u=a.get("browser_download_url","")
            if "aarch64" in name.lower():
                continue
            if re.search(rf"/{re.escape(tag)}(?:-x86_64)?\.sha512sum$",u):
                sumurl=u
                break
    return tarurl,sumurl

seen=set()
rows=[]
for rel in releases:
    tag=rel.get("tag_name","")
    if tag in seen or not re.fullmatch(r"GE-Proton\d+-\d+",tag):
        continue
    seen.add(tag)
    tarurl,sumurl=select_assets(rel,tag)
    if tarurl:
        nums=list(map(int,re.findall(r"\d+",tag)))
        rows.append(((nums[0],nums[1]),tag,tarurl,sumurl))

for _,tag,tarurl,sumurl in sorted(rows,reverse=True):
    print(f"{tag}\t{tarurl}\t{sumurl}")
PY
}
fetch_ge_tag() {
    local tag="$1"
    local out="$2"
    curl -fsSL --max-time 25 \
        "https://api.github.com/repos/$GE_REPO/releases/tags/$tag" \
        -o "$out"
}

resolve_ge_tag() {
    local tag="$1"
    local json="$2"
    python3 - "$json" "$tag" <<'PY'
import json,sys,re
d=json.load(open(sys.argv[1]))
tag=sys.argv[2]
assets=d.get("assets",[])
by_name={a.get("name",""):a.get("browser_download_url","") for a in assets}

tarurl=""
sumurl=""
for n in (f"{tag}-x86_64.tar.gz", f"{tag}.tar.gz"):
    if by_name.get(n):
        tarurl=by_name[n]
        break
for n in (f"{tag}-x86_64.sha512sum", f"{tag}.sha512sum"):
    if by_name.get(n):
        sumurl=by_name[n]
        break

if not tarurl:
    for a in assets:
        name=a.get("name","")
        u=a.get("browser_download_url","")
        if "aarch64" in name.lower():
            continue
        if re.search(rf"/{re.escape(tag)}(?:-x86_64)?\.tar\.gz$",u):
            tarurl=u
            break

if not sumurl:
    for a in assets:
        name=a.get("name","")
        u=a.get("browser_download_url","")
        if "aarch64" in name.lower():
            continue
        if re.search(rf"/{re.escape(tag)}(?:-x86_64)?\.sha512sum$",u):
            sumurl=u
            break

if tarurl:
    print(f"{tag}\t{tarurl}\t{sumurl}")
PY
}
fetch_gdk_releases() {
    local repo="$1" out="$2"
    curl -fsSL --max-time 25 \
        "https://api.github.com/repos/$repo/releases?per_page=100" -o "$out"
}

build_gdk_menu() {
    local json="$1"
    local menu="$2"
    local custom="$3"
    python3 - "$json" "$custom" > "$menu" <<'PY_GDK'
import json
import re
import sys

with open(sys.argv[1], encoding="utf-8") as releases_file:
    releases = json.load(releases_file)
custom = sys.argv[2] == "1"
rows = []
for rel in releases if isinstance(releases, list) else []:
    if rel.get("draft") or rel.get("prerelease"):
        continue
    tag = rel.get("tag_name") or ""
    if custom:
        match = re.fullmatch(r"release-(\d+)-(\d+)(?:-(\d+))?", tag)
    else:
        release_name = rel.get("name") or ""
        match = re.search(r"GDK-Proton(\d+)-(\d+)", release_name)
        if not match:
            match = re.fullmatch(r"release(\d+)-(\d+)", tag)
    if not match:
        continue
    major, minor = map(int, match.groups()[:2])
    runner = f"GDK-Proton{major}-{minor}"
    revision = 0
    if custom:
        revision = int(match.group(3) or 0)
        base_runner = runner
        runner += f"-Custom-{revision}" if revision else "-Custom"
        archive_names = (f"{runner}-x86_64.tar.gz", f"{runner}.tar.gz")
        if not revision:
            archive_names = (f"{base_runner}-x86_64.tar.gz", *archive_names)
    else:
        archive_names = (f"{runner}.tar.gz", f"GE-Proton{major}-{minor}.tar.gz")
    assets = {a.get("name"): a for a in rel.get("assets", []) if a.get("browser_download_url")}
    asset = next((assets[name] for name in archive_names if name in assets), None)
    if not asset:
        continue
    digest = asset.get("digest") or ""
    sha = digest[7:] if digest.startswith("sha256:") else ""
    asset_id = asset.get("id")
    if not custom or not isinstance(asset_id, int):
        asset_id = ""
    rows.append(((major, minor, revision), runner, asset["browser_download_url"], sha, asset_id))

for _, name, url, sha, asset_id in sorted(rows, key=lambda row: row[:2], reverse=True):
    print(f"{name}\t{url}\t{sha}\t{asset_id}")
PY_GDK
}

install_gdk() {
    local repo="$1" custom=0
    [ "$repo" = "$GDK_CUSTOM_REPO" ] && custom=1
    require_net || return
    local tmp json menu_file
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/gdk-list.XXXXXX")" || return
    json="$tmp/releases.json"
    clear
    echo "$(i18n loading_gdk)"
    if ! fetch_gdk_releases "$repo" "$json"; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n releases_fetch_failed "$repo")"
        return
    fi
    menu_file="$tmp/menu.tsv"
    if ! build_gdk_menu "$json" "$menu_file" "$custom" || [ ! -s "$menu_file" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n release_compatible_none "$repo")"
        return
    fi

    local opts=() name tarurl sha state
    while IFS=$'\t' read -r name tarurl sha; do
        [ -n "$name" ] || continue
        if [ -d "$CUSTOM_DIR/${name}-UMU" ]; then
            state="$(i18n state_installed_protected)"
        else
            state="$(i18n state_available)"
        fi
        opts+=("$name" "$state")
    done < "$menu_file"

    if command -v dialog >/dev/null 2>&1; then
        name="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n install_gdk_title) — $repo" \
          --menu "$(i18n help_gdk_versions)"  \
          22 96 14 "${opts[@]}")" || { rm -rf "$tmp"; return; }
    else
        clear
        cut -f1 "$menu_file"
        echo
        printf "%s" "$(i18n version_to_install_prompt)"
        read -r name
    fi
    [ -n "$name" ] || { rm -rf "$tmp"; return; }

    local line target asset_id
    line="$(awk -F '\t' -v t="$name" '$1==t {print; exit}' "$menu_file")"
    [ -n "$line" ] || { rm -rf "$tmp"; msg "$(i18n release_invalid)" "$(i18n archive_missing "$name")"; return; }
    tarurl="$(printf '%s' "$line" | cut -f2)"
    sha="$(printf '%s' "$line" | cut -f3)"
    asset_id="$(printf '%s' "$line" | cut -f4)"
    target="$CUSTOM_DIR/${name}-UMU"

    if [ -e "$target" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_protected)" "$(i18n runner_exists_body "$name-UMU")"
        return
    fi

    if ! yesno "$(i18n install_named "$name-UMU")" "$(i18n install_confirm_basic "$target")"; then
        rm -rf "$tmp"
        return
    fi
    if ! ensure_umu_for_runner; then
        rm -rf "$tmp"
        return
    fi

    local stage tarname extracted candidate actual
    stage="$RUNNER_STAGING_ROOT/${name}-UMU.$(date '+%Y%m%d-%H%M%S').$$"
    mkdir -p "$stage/download" "$stage/extracted"
    tarname="$(basename "$tarurl")"

    clear
    echo "$(i18n downloading "$name")"
    if ! curl -fL --progress-bar "$tarurl" -o "$stage/download/$tarname"; then
        if [ -z "$asset_id" ] || ! curl -fL --progress-bar -H 'Accept: application/octet-stream' \
            "https://api.github.com/repos/$repo/releases/assets/$asset_id" -o "$stage/download/$tarname"; then
            rm -rf "$tmp" "$stage"
            msg "$(i18n runner_error "GDK-Proton")" "$(i18n download_failed)"
            return
        fi
    fi

    if [ -n "$sha" ]; then
        echo "$(i18n verify_github_sha256)"
        actual="$(sha256sum "$stage/download/$tarname" | awk '{print $1}')"
        if [ "$actual" != "$sha" ]; then
            rm -rf "$tmp" "$stage"
            msg "$(i18n runner_error "GDK-Proton")" "$(i18n checksum_invalid_github)"
            return
        fi
    else
        log "WARNING GitHub asset digest absent for $name"
    fi

    echo "$(i18n extracting_staging)"
    if ! tar --no-same-owner -xzf "$stage/download/$tarname" -C "$stage/extracted"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n extract_failed_simple)"
        return
    fi

    extracted="$(find "$stage/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    if [ -z "$extracted" ] || [ ! -s "$extracted/proton" ] ||
       [ ! -s "$extracted/files/bin/wine" ] ||
       [ ! -s "$extracted/files/bin/wineserver" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n runner_unexpected_structure "GDK-Proton")"
        return
    fi

    candidate="$stage/candidate"
    if ! mv -T "$extracted" "$candidate" || ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n runner_finalize_failed)"
        return
    fi
    chmod +x "$candidate/proton" "$candidate/bin/wine" "$candidate/bin/wine64" \
        "$candidate/bin/wineserver" "$candidate/umu-batocera/umu-root-runner.py" 2>/dev/null || true

    mkdir -p "$candidate/umu-batocera"
    cat > "$candidate/umu-batocera/runner-info" <<EOF
RUNNER=$name
RUNNER_FAMILY=GDK-Proton
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release
SOURCE_REPO=$repo
SOURCE_URL=$tarurl
SOURCE_SHA256=${sha:-unavailable}
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF

    if ! write_manifest "$candidate" || ! verify_runner_manifest "$candidate"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n runner_integrity_failed)"
        return
    fi

    if ! prepare_runtime_for_runner "$candidate"; then rm -rf "$tmp" "$stage"; return; fi

    if [ -e "$target" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n conflict)" "$(i18n runner_conflict_body "$target")"
        return
    fi

    echo "$(i18n atomic_install "$name-UMU")"
    if ! mv -T -n "$candidate" "$target" || [ -e "$candidate" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GDK-Proton")" "$(i18n runner_finalize_failed)"
        return
    fi

    rm -rf "$tmp" "$stage"
    log "Installed immutable ${name}-UMU provider=GDK-Proton source=$repo"
    msg "$(i18n runner_installed)" "$(i18n runner_installed_body "$name-UMU" "GDK-Proton")"
}

install_gdk_menu() {
    while true; do
        local choice
        choice="$(menu_choice "$(i18n install_gdk_title)" --description "$(i18n gdk_source_prompt)" \
            "1" "$GDK_CUSTOM_REPO" \
            "2" "$GDK_REPO" \
            "0" "$(i18n back)")" || return
        case "$choice" in
            1) install_gdk "$GDK_CUSTOM_REPO" ;;
            2) install_gdk "$GDK_REPO" ;;
            0|"") return ;;
        esac
    done
}

fetch_cachy_releases() {
    local out="$1"
    curl -fsSL --max-time 25 \
        "https://api.github.com/repos/$CACHY_REPO/releases?per_page=100" -o "$out"
}

build_cachy_menu() {
    local json="$1"
    local menu="$2"
    python3 - "$json" > "$menu" <<'PY_CACHY'
import json,sys,re
rels=json.load(open(sys.argv[1],encoding="utf-8"))
rows=[]
for rel in rels if isinstance(rels,list) else []:
    if rel.get("draft") or rel.get("prerelease"):
        continue
    tag=rel.get("tag_name","") or ""
    m=re.fullmatch(r"cachyos-(\d+\.\d+-[0-9]+)-slr",tag)
    if not m:
        continue
    version=m.group(1)
    base=f"proton-cachyos-{version}-slr-x86_64"
    assets={a.get("name",""):a for a in rel.get("assets",[])}
    tar=assets.get(base+".tar.xz")
    chk=assets.get(base+".sha512sum")
    if not tar:
        continue
    rows.append((rel.get("published_at","") or "", version,
                 tar.get("browser_download_url",""),
                 chk.get("browser_download_url","") if chk else ""))
for _,version,url,chk in sorted(rows,reverse=True):
    print(f"Proton-CachyOS-{version}\t{url}\t{chk}")
PY_CACHY
}

install_cachy() {
    require_net || return
    local tmp json menu_file
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/cachy-list.XXXXXX")"
    json="$tmp/releases.json"
    clear
    echo "$(i18n loading_cachyos)"
    if ! fetch_cachy_releases "$json"; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n releases_fetch_failed "Proton-CachyOS")"
        return
    fi
    menu_file="$tmp/menu.tsv"
    build_cachy_menu "$json" "$menu_file"
    if [ ! -s "$menu_file" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n release_slr_none)"
        return
    fi

    local opts=() name tarurl sumurl state
    while IFS=$'\t' read -r name tarurl sumurl; do
        [ -n "$name" ] || continue
        if [ -d "$CUSTOM_DIR/${name}-UMU" ]; then state="$(i18n state_installed_protected)"; else state="$(i18n state_available_slr)"; fi
        opts+=("$name" "$state")
    done < "$menu_file"

    if command -v dialog >/dev/null 2>&1; then
        name="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n install_cachyos_title)" \
          --menu "$(i18n cachyos_menu_desc)"  \
          22 100 14 "${opts[@]}")" || { rm -rf "$tmp"; return; }
    else
        clear; cut -f1 "$menu_file"; echo; printf "%s" "$(i18n version_to_install_prompt)"; read -r name
    fi
    [ -n "$name" ] || { rm -rf "$tmp"; return; }

    local line target
    line="$(awk -F '\t' -v t="$name" '$1==t {print; exit}' "$menu_file")"
    [ -n "$line" ] || { rm -rf "$tmp"; msg "$(i18n release_invalid)" "$(i18n archive_missing "$name")"; return; }
    tarurl="$(printf '%s' "$line" | cut -f2)"
    sumurl="$(printf '%s' "$line" | cut -f3)"
    target="$CUSTOM_DIR/${name}-UMU"
    if [ -e "$target" ]; then rm -rf "$tmp"; msg "$(i18n runner_protected)" "$(i18n runner_exists_body "$name-UMU")"; return; fi

    if ! yesno "$(i18n install_named "$name-UMU")" "$(i18n install_confirm_source "Proton-CachyOS SLR x86_64" "$(i18n verify_upstream_sha512)" "$target")"; then rm -rf "$tmp"; return; fi
    if ! ensure_umu_for_runner; then rm -rf "$tmp"; return; fi

    local stage tarname sumname extracted candidate
    stage="$RUNNER_STAGING_ROOT/${name}-UMU.$(date '+%Y%m%d-%H%M%S').$$"
    mkdir -p "$stage/download" "$stage/extracted"
    tarname="$(basename "$tarurl")"
    clear; echo "$(i18n downloading_build "$name" "SLR x86_64")"
    if ! curl -fL --progress-bar "$tarurl" -o "$stage/download/$tarname"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n download_failed)"; return; fi

    if [ -n "$sumurl" ]; then
        sumname="$(basename "$sumurl")"
        echo "$(i18n verify_upstream_sha512)"
        if ! curl -fsSL "$sumurl" -o "$stage/download/$sumname" || ! (cd "$stage/download" && sha512sum -c "$sumname" >>"$LOG" 2>&1); then
            rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n checksum_invalid_sha512)"; return
        fi
        echo "$(i18n checksum_verified)"
    else
        log "WARNING upstream SHA512 asset absent for $name"
    fi

    echo "$(i18n extracting_staging)"
    if ! tar -xJf "$stage/download/$tarname" -C "$stage/extracted"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n extract_xz_failed)"; return; fi
    extracted="$(find "$stage/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    if [ -z "$extracted" ] || [ ! -s "$extracted/proton" ] || [ ! -s "$extracted/files/bin/wine" ] || [ ! -s "$extracted/files/bin/wineserver" ]; then
        rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n runner_unexpected_structure "Proton-CachyOS")"; return
    fi

    candidate="$stage/candidate"
    if ! mv -T "$extracted" "$candidate" || ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n error)" "$(i18n extraction_failed)"
        return 1
    fi
    chmod +x "$candidate/proton" "$candidate/bin/wine" "$candidate/bin/wine64" "$candidate/bin/wineserver" "$candidate/umu-batocera/umu-root-runner.py" 2>/dev/null || true
    mkdir -p "$candidate/umu-batocera"
    cat > "$candidate/umu-batocera/runner-info" <<EOF
RUNNER=$name
RUNNER_FAMILY=Proton-CachyOS
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release-slr-x86_64
SOURCE_REPO=$CACHY_REPO
SOURCE_URL=$tarurl
SOURCE_SHA512_FILE=${sumurl:-unavailable}
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF
    if ! write_manifest "$candidate" || ! verify_runner_manifest "$candidate"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n runner_integrity_failed)"; return; fi
    if ! prepare_runtime_for_runner "$candidate"; then rm -rf "$tmp" "$stage"; return; fi

    if [ -e "$target" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n conflict)" "$(i18n runner_conflict_body "$target")"; return; fi
    echo "$(i18n atomic_install "$name-UMU")"
    if ! mv -T -n "$candidate" "$target" || [ -e "$candidate" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-CachyOS")" "$(i18n runner_finalize_failed)"; return; fi
    rm -rf "$tmp" "$stage"
    log "Installed immutable ${name}-UMU provider=Proton-CachyOS asset=SLR-x86_64"
    msg "$(i18n runner_installed)" "$(i18n runner_installed_build_body "$name-UMU" "Proton-CachyOS" "SLR x86_64")"
}

fetch_em_releases() {
    local out="$1"
    curl -fsSL --max-time 25 \
        "https://api.github.com/repos/$EM_REPO/releases?per_page=100" -o "$out"
}

build_em_menu() {
    local json="$1"
    local menu="$2"
    python3 - "$json" > "$menu" <<'PY_EM'
import json,sys,re
rels=json.load(open(sys.argv[1],encoding="utf-8"))
rows=[]
for rel in rels if isinstance(rels,list) else []:
    if rel.get("draft"):
        continue
    tag=rel.get("tag_name","") or ""
    assets={a.get("name",""):a for a in rel.get("assets",[])}
    for name,a in assets.items():
        m=re.fullmatch(r"proton-EM-(.+)\.tar\.xz",name,re.I)
        if not m:
            continue
        version=m.group(1)
        sumname=f"proton-EM-{version}.sha256sum"
        chk=assets.get(sumname)
        url=a.get("browser_download_url","") or ""
        if not url:
            continue
        rows.append((rel.get("published_at","") or "", version, tag, url,
                     chk.get("browser_download_url","") if chk else ""))
for _,version,tag,url,chk in sorted(rows,reverse=True):
    print(f"proton-EM-{version}\t{tag}\t{url}\t{chk}")
PY_EM
}

install_em() {
    local requested="${1:-}" noninteractive="${2:-0}"
    require_net || return
    local tmp json menu_file
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/em-list.XXXXXX")"
    json="$tmp/releases.json"
    clear
    echo "$(i18n loading_em)"
    if ! fetch_em_releases "$json"; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "Proton-EM")" "$(i18n releases_fetch_failed "Proton-EM")"
        return
    fi
    menu_file="$tmp/menu.tsv"
    build_em_menu "$json" "$menu_file"
    if [ ! -s "$menu_file" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "Proton-EM")" "$(i18n release_tar_compatible_none "Proton-EM")"
        return
    fi

    local opts=() name tag tarurl sumurl state
    while IFS=$'\t' read -r name tag tarurl sumurl; do
        [ -n "$name" ] || continue
        if [ -d "$CUSTOM_DIR/${name}-UMU" ]; then
            state="$(i18n state_installed_protected)"
        elif [ -z "$sumurl" ]; then
            state="$(i18n state_not_installable_checksum)"
        else
            state="$(i18n state_available) ($tag)"
        fi
        opts+=("$name" "$state")
    done < "$menu_file"

    if [ -n "$requested" ]; then
        name="${requested%-UMU}"
    elif command -v dialog >/dev/null 2>&1; then
        name="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n install_em_title)" \
          --menu "$(i18n em_menu_desc)"  \
          24 105 16 "${opts[@]}")" || { rm -rf "$tmp"; return; }
    else
        clear; cut -f1 "$menu_file"; echo; printf "%s" "$(i18n version_to_install_prompt)"; read -r name
    fi
    [ -n "$name" ] || { rm -rf "$tmp"; return; }

    local line target
    line="$(awk -F '\t' -v t="$name" '$1==t {print; exit}' "$menu_file")"
    [ -n "$line" ] || { rm -rf "$tmp"; msg "$(i18n release_invalid)" "$(i18n archive_missing "$name")"; return; }
    tag="$(printf '%s' "$line" | cut -f2)"
    tarurl="$(printf '%s' "$line" | cut -f3)"
    sumurl="$(printf '%s' "$line" | cut -f4)"
    target="$CUSTOM_DIR/${name}-UMU"
    if [ -e "$target" ]; then
        if [ "$noninteractive" = "1" ] && verify_runner_manifest "$target"; then rm -rf "$tmp"; echo "already-installed: $name-UMU"; return 0; fi
        rm -rf "$tmp"; msg "$(i18n runner_protected)" "$(i18n runner_exists_body "$name-UMU")"; return 2
    fi

    if [ -z "$sumurl" ]; then
        rm -rf "$tmp"
        msg "$(i18n proton_not_installable "Proton-EM")" "$(i18n checksum_required_sha256 "$tag")"
        return
    fi
    if [ "$noninteractive" != "1" ] && ! yesno "$(i18n install_named "$name-UMU")" "$(i18n install_confirm_source "BananaWorks07/Proton ($tag)" "$(i18n verify_sha256_upstream_required)" "$target")"; then rm -rf "$tmp"; return; fi
    if ! ensure_umu_for_runner; then rm -rf "$tmp"; return; fi

    local stage tarname sumname extracted candidate
    stage="$RUNNER_STAGING_ROOT/${name}-UMU.$(date '+%Y%m%d-%H%M%S').$$"
    mkdir -p "$stage/download" "$stage/extracted"
    tarname="$(basename "$tarurl")"
    sumname="$(basename "$sumurl")"
    clear; echo "$(i18n downloading "$name")"
    if ! curl -fL --progress-bar "$tarurl" -o "$stage/download/$tarname"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n download_failed)"; return; fi

    echo "$(i18n verify_upstream_sha256)"
    if ! curl -fsSL "$sumurl" -o "$stage/download/$sumname"; then
        rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n checksum_download_sha256_failed)"; return
    fi
    if ! (cd "$stage/download" && sha256sum -c "$sumname" >>"$LOG" 2>&1); then
        # Some upstream checksum files may contain a path/name that differs from the downloaded basename.
        local expected actual
        expected="$(awk 'NF {print $1; exit}' "$stage/download/$sumname")"
        actual="$(sha256sum "$stage/download/$tarname" | awk '{print $1}')"
        if [ -z "$expected" ] || [ "$expected" != "$actual" ]; then
            rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n checksum_invalid_sha256)"; return
        fi
    fi
    echo "$(i18n checksum_verified)"

    echo "$(i18n extracting_staging)"
    if ! tar -xJf "$stage/download/$tarname" -C "$stage/extracted"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n extract_xz_failed)"; return; fi
    extracted="$(find "$stage/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    if [ -z "$extracted" ] || [ ! -s "$extracted/proton" ] || [ ! -s "$extracted/files/bin/wine" ] || [ ! -s "$extracted/files/bin/wineserver" ]; then
        rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n runner_unexpected_structure "Proton-EM")"; return
    fi

    candidate="$stage/candidate"
    if ! mv -T "$extracted" "$candidate" || ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n error)" "$(i18n extraction_failed)"
        return 1
    fi
    chmod +x "$candidate/proton" "$candidate/bin/wine" "$candidate/bin/wine64" "$candidate/bin/wineserver" "$candidate/umu-batocera/umu-root-runner.py" 2>/dev/null || true
    mkdir -p "$candidate/umu-batocera"
    cat > "$candidate/umu-batocera/runner-info" <<EOF
RUNNER=$name
RUNNER_FAMILY=Proton-EM
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release
SOURCE_REPO=$EM_REPO
SOURCE_TAG=$tag
SOURCE_URL=$tarurl
SOURCE_SHA256_FILE=$sumurl
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF
    if ! write_manifest "$candidate" || ! verify_runner_manifest "$candidate"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n runner_integrity_failed)"; return; fi
    if ! prepare_runtime_for_runner "$candidate"; then rm -rf "$tmp" "$stage"; return; fi

    if [ -e "$target" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n conflict)" "$(i18n runner_conflict_body "$target")"; return; fi
    echo "$(i18n atomic_install "$name-UMU")"
    if ! mv -T -n "$candidate" "$target" || [ -e "$candidate" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "Proton-EM")" "$(i18n runner_finalize_failed)"; return; fi
    rm -rf "$tmp" "$stage"
    log "Installed immutable ${name}-UMU provider=Proton-EM tag=$tag"
    msg "$(i18n runner_installed)" "$(i18n runner_installed_release_body "$name-UMU" "Proton-EM" "$tag")"
}
fetch_dw_releases() {
    local out="$1"
    curl -fsSL --max-time 25 \
        "https://api.github.com/repos/$DW_REPO/releases?per_page=100" -o "$out"
}

build_dw_menu() {
    local json="$1"
    local menu="$2"
    python3 - "$json" > "$menu" <<'PY_DW'
import json,sys,re
rels=json.load(open(sys.argv[1],encoding="utf-8"))
rows=[]
for rel in rels if isinstance(rels,list) else []:
    if rel.get("draft"):
        continue
    tag=rel.get("tag_name","") or ""
    assets={a.get("name",""):a for a in rel.get("assets",[])}
    for name,a in assets.items():
        m=re.fullmatch(r"dwproton-(.+)-x86_64\.tar\.xz",name,re.I)
        if not m:
            continue
        version=m.group(1)
        sumname=f"dwproton-{version}-x86_64.sha512sum"
        chk=assets.get(sumname)
        url=a.get("browser_download_url","") or ""
        if not url:
            continue
        rows.append((rel.get("published_at","") or "", version, tag, url,
                     chk.get("browser_download_url","") if chk else ""))
def version_key(row):
    version=row[1]
    return tuple(int(x) for x in re.findall(r"\d+", version))
for _,version,tag,url,chk in sorted(rows,key=version_key,reverse=True):
    print(f"dwproton-{version}\t{tag}\t{url}\t{chk}")
PY_DW
}

install_dw() {
    require_net || return
    local tmp json menu_file
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/dw-list.XXXXXX")"
    json="$tmp/releases.json"
    clear
    echo "$(i18n loading_dw)"
    if ! fetch_dw_releases "$json"; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "DW-Proton")" "$(i18n releases_fetch_failed "DW-Proton")"
        return
    fi
    menu_file="$tmp/menu.tsv"
    build_dw_menu "$json" "$menu_file"
    if [ ! -s "$menu_file" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "DW-Proton")" "$(i18n release_tar_compatible_none "DW-Proton")"
        return
    fi

    local opts=() name tag tarurl sumurl state
    while IFS=$'\t' read -r name tag tarurl sumurl; do
        [ -n "$name" ] || continue
        if [ -d "$CUSTOM_DIR/${name}-UMU" ]; then
            state="$(i18n state_installed_protected)"
        elif [ -z "$sumurl" ]; then
            state="$(i18n state_not_installable_checksum)"
        else
            state="$(i18n state_available) ($tag)"
        fi
        opts+=("$name" "$state")
    done < "$menu_file"

    if command -v dialog >/dev/null 2>&1; then
        name="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n install_dw_title)" \
          --menu "$(i18n dw_menu_desc)" \
          24 105 16 "${opts[@]}")" || { rm -rf "$tmp"; return; }
    else
        clear; cut -f1 "$menu_file"; echo; printf "%s" "$(i18n version_to_install_prompt)"; read -r name
    fi
    [ -n "$name" ] || { rm -rf "$tmp"; return; }

    local line target
    line="$(awk -F '\t' -v t="$name" '$1==t {print; exit}' "$menu_file")"
    [ -n "$line" ] || { rm -rf "$tmp"; msg "$(i18n release_invalid)" "$(i18n archive_missing "$name")"; return; }
    tag="$(printf '%s' "$line" | cut -f2)"
    tarurl="$(printf '%s' "$line" | cut -f3)"
    sumurl="$(printf '%s' "$line" | cut -f4)"
    target="$CUSTOM_DIR/${name}-UMU"
    if [ -e "$target" ]; then rm -rf "$tmp"; msg "$(i18n runner_protected)" "$(i18n runner_exists_body "$name-UMU")"; return; fi

    if [ -z "$sumurl" ]; then
        rm -rf "$tmp"
        msg "$(i18n proton_not_installable "DW-Proton")" "$(i18n checksum_required_sha512 "$tag")"
        return
    fi
    if ! yesno "$(i18n install_named "$name-UMU")" "$(i18n install_confirm_source "dawn-winery/dwproton-mirror ($tag)" "$(i18n verify_sha512_upstream_required)" "$target")"; then rm -rf "$tmp"; return; fi
    if ! ensure_umu_for_runner; then rm -rf "$tmp"; return; fi

    local stage tarname sumname extracted candidate
    stage="$RUNNER_STAGING_ROOT/${name}-UMU.$(date '+%Y%m%d-%H%M%S').$$"
    mkdir -p "$stage/download" "$stage/extracted"
    tarname="$(basename "$tarurl")"
    sumname="$(basename "$sumurl")"
    clear; echo "$(i18n downloading "$name")"
    if ! curl -fL --progress-bar "$tarurl" -o "$stage/download/$tarname"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n download_failed)"; return; fi

    echo "$(i18n verify_upstream_sha512)"
    if ! curl -fsSL "$sumurl" -o "$stage/download/$sumname"; then
        rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n checksum_download_sha512_failed)"; return
    fi
    if ! (cd "$stage/download" && sha512sum -c "$sumname" >>"$LOG" 2>&1); then
        # Some upstream checksum files may contain a path/name that differs from the downloaded basename.
        local expected actual
        expected="$(awk 'NF {print $1; exit}' "$stage/download/$sumname")"
        actual="$(sha512sum "$stage/download/$tarname" | awk '{print $1}')"
        if [ -z "$expected" ] || [ "$expected" != "$actual" ]; then
            rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n checksum_invalid_sha512)"; return
        fi
    fi
    echo "$(i18n checksum_verified)"

    echo "$(i18n extracting_staging)"
    if ! tar -xJf "$stage/download/$tarname" -C "$stage/extracted"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n extract_xz_failed)"; return; fi
    extracted="$(find "$stage/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    if [ -z "$extracted" ] || [ ! -s "$extracted/proton" ] || [ ! -s "$extracted/files/bin/wine" ] || [ ! -s "$extracted/files/bin/wineserver" ]; then
        rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n runner_unexpected_structure "DW-Proton")"; return
    fi

    candidate="$stage/candidate"
    if ! mv -T "$extracted" "$candidate" || ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n error)" "$(i18n extraction_failed)"
        return 1
    fi
    chmod +x "$candidate/proton" "$candidate/bin/wine" "$candidate/bin/wine64" "$candidate/bin/wineserver" "$candidate/umu-batocera/umu-root-runner.py" 2>/dev/null || true
    mkdir -p "$candidate/umu-batocera"
    cat > "$candidate/umu-batocera/runner-info" <<EOF
RUNNER=$name
RUNNER_FAMILY=DW-Proton
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release
SOURCE_REPO=$DW_REPO
SOURCE_TAG=$tag
SOURCE_URL=$tarurl
SOURCE_SHA512_FILE=$sumurl
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF
    if ! write_manifest "$candidate" || ! verify_runner_manifest "$candidate"; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n runner_integrity_failed)"; return; fi
    if ! prepare_runtime_for_runner "$candidate"; then rm -rf "$tmp" "$stage"; return; fi

    if [ -e "$target" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n conflict)" "$(i18n runner_conflict_body "$target")"; return; fi
    echo "$(i18n atomic_install "$name-UMU")"
    if ! mv -T -n "$candidate" "$target" || [ -e "$candidate" ]; then rm -rf "$tmp" "$stage"; msg "$(i18n runner_error "DW-Proton")" "$(i18n runner_finalize_failed)"; return; fi
    rm -rf "$tmp" "$stage"
    log "Installed immutable ${name}-UMU provider=DW-Proton tag=$tag"
    msg "$(i18n runner_installed)" "$(i18n runner_installed_release_body "$name-UMU" "DW-Proton" "$tag")"
}

# A Wine distribution is a separate UMU compatibility tool. Its entry point
# receives the executable directly, without a Proton verb or a foreign prefix.
wine_layout_ok() {
    local r="$1" file
    for file in "$r" "$r"/{bin,files,files/bin,umu-batocera,graphics} "$r"/graphics/{dxvk,vkd3d-proton}{,/x64,/x32}; do
        [ -d "$file" ] && [ ! -L "$file" ] || return 1
    done
    for file in files/bin/wine files/bin/wineserver bin/wine bin/wineserver umu-batocera/wine-entry.py; do
        [ -x "$r/$file" ] && [ -s "$r/$file" ] || return 1
    done
    for file in wine-components.json toolmanifest.vdf graphics/dxvk/{x64,x32}/{dxgi,d3d9,d3d11}.dll \
                graphics/vkd3d-proton/{x64,x32}/{d3d12,d3d12core}.dll; do
        [ -s "$r/$file" ] && [ ! -L "$r/$file" ] || return 1
    done
}

wine_cli_version_ok() {
    local version
    version="$(umu_version)"
    # The zipapp prints its version followed by the host Python version.
    [[ "$version" =~ ^v?([0-9]+)\.([0-9]+)(\.|$) ]] || return 1
    (( BASH_REMATCH[1] > 1 || ( BASH_REMATCH[1] == 1 && BASH_REMATCH[2] >= 4 ) ))
}

wine_catalog() {
    python3 -IB "$ROOT/helpers/wine-catalog.py" "$@" --cache "$UMU_DIR/cache/wine-catalog"
}

# Staging and lock ownership end with the subshell, including on cancellation.
install_wine() (
    local family="$1" tag="${2:-}" allow="${3:-}" label name candidate tmp target
    local cli=0 archive item line checksum state title details rc
    local -a opts=() extra=()
    case "$family" in
        vanilla) label=Vanilla ;;
        tkg) label=TKG ;;
        *) return 64 ;;
    esac
    title="Wine $label + UMU"
    if [ -n "$tag" ]; then
        cli=1
        # The command line never opens a dialog (including runtime bootstrap).
        msg() { printf '%s\n%b\n' "$1" "$2" >&2; }
        case "$allow" in --allow-legacy) extra=(--allow-legacy) ;; "") ;; *) return 64 ;; esac
    fi
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/wine-install.XXXXXX")" || return 1
    trap 'rm -rf -- "$tmp"' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    if [ "$cli" = 0 ]; then
        clear
        echo "$(i18n wine_loading "$label")"
        if ! wine_catalog list "$family" > "$tmp/menu" 2>"$tmp/errors" || [ ! -s "$tmp/menu" ]; then
            cat "$tmp/errors" >>"$LOG"
            msg "$title" "$(i18n wine_error "$LOG")\n$(tail -c 400 "$tmp/errors")"
            return 1
        fi
        local available legacy
        available="$(i18n state_available)"
        legacy="$(i18n wine_legacy_label)"
        while IFS=$'\t' read -r tag archive item checksum; do
            [ -n "$item" ] || continue
            state="$available"
            case "$archive" in *-wow64.*) state="$state · WoW64" ;; *) state="$state · amd64" ;; esac
            [ "$checksum" != legacy ] || state="$state · $legacy"
            if [ -e "$CUSTOM_DIR/$item" ] || [ -L "$CUSTOM_DIR/$item" ]; then state="$(i18n state_installed_protected)"; fi
            opts+=("$tag" "$state")
        done < "$tmp/menu"
        [ "${#opts[@]}" -gt 0 ] || return 1
        if command -v dialog >/dev/null 2>&1; then
            tag="$(menu_choice "$title" --description "$(i18n wine_choose)" "${opts[@]}")" || return 0
        else
            cut -f1-2 "$tmp/menu"
            printf '%s' "$(i18n version_to_install_prompt)"
            read -r tag || return 0
        fi
        [ -n "$tag" ] || return 0
        line="$(awk -F '\t' -v t="$tag" '($1 "!")==(t "!"){print;exit}' "$tmp/menu")"
        [ -n "$line" ] || { msg "$title" "$(i18n release_invalid)"; return 1; }
        IFS=$'\t' read -r tag archive item checksum <<<"$line"
    fi
    [[ "$tag" =~ ^[0-9][A-Za-z0-9._-]*$ ]] || return 64
    name="Wine-$label-$tag-UMU"
    target="$CUSTOM_DIR/$name"
    if [ -e "$target" ] || [ -L "$target" ]; then
        msg "$title" "$(i18n runner_exists_body "$name")"
        return 66
    fi
    if [ "$cli" = 0 ]; then
        [ "$name" = "$item" ] || return 1
        yesno "$title" "$(i18n wine_confirm "$archive" "$target")" || return 0
        if [ "$checksum" = legacy ]; then
            yesno "$title" "$(i18n wine_legacy_warning)" || return 0
            extra=(--allow-legacy)
        fi
    fi
    exec 7>"$UMU_DIR/.wine-install.lock" || return 1
    if ! flock -n 7 || umu_process_active; then
        msg "$title" "$(i18n wine_busy)"
        return 1
    fi
    ensure_umu_for_runner || return 1
    if ! wine_cli_version_ok; then
        msg "$title" "$(i18n wine_umu_version "$(umu_version)")"
        return 1
    fi
    candidate="$tmp/$name"
    echo "$(i18n downloading "$name")"
    wine_catalog stage "$family" "$tag" "$candidate" "${extra[@]}" 2>&1 | tee -a "$LOG" "$tmp/stage.log"
    rc=${PIPESTATUS[0]}
    if [ "$rc" -ne 0 ]; then
        msg "$title" "$(i18n wine_error "$LOG")\n$(tail -c 400 "$tmp/stage.log")"
        return "$rc"
    fi
    if ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/" ||
       ! cp --remove-destination "$ROOT/helpers/wine-toolmanifest.vdf" "$candidate/toolmanifest.vdf" ||
       ! chmod +x "$candidate"/bin/{wine,wine64,wineserver} "$candidate"/umu-batocera/{wine-entry,umu-root-runner}.py ||
       ! wine_layout_ok "$candidate"; then
        msg "$title" "$(i18n runner_unexpected_structure "$name")"
        return 1
    fi
    details="$(python3 -I - "$candidate/wine-components.json" "$name" <<'PYMETA'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
if data['runner'] != sys.argv[2]:
    raise SystemExit('Wine catalog changed while installing')
print('DXVK ' + data['dxvk'] + ' · VKD3D-Proton ' + (data['vkd3d-proton'] if data.get('vkd3d_enabled', True) else 'OFF'))
PYMETA
)" || return 1
    cat >"$(runner_state_path "$candidate")" <<EOF
RUNNER=${name%-UMU}
RUNNER_FAMILY=Wine-$label
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release
SOURCE_REPO=Kron4ek/Wine-Builds
SOURCE_TAG=$tag
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF
    [ "$?" = 0 ] || return 1
    if ! write_manifest "$candidate" || ! verify_runner_manifest "$candidate"; then
        msg "$title" "$(i18n runner_integrity_failed)"
        return 1
    fi
    prepare_runtime_for_runner "$candidate" || return 1
    if umu_process_active || [ -L "$target" ] || [ -e "$target" ] ||
       ! mv -nT -- "$candidate" "$target" || [ -e "$candidate" ]; then
        msg "$title" "$(i18n runner_finalize_failed)"
        return 1
    fi
    log "Installed immutable $name provider=Kron4ek $details"
    msg "$(i18n runner_installed)" "$(i18n wine_installed "$name" "$details")"
    return 0
)

install_runner_menu() {
    while true; do
        local choice
        choice="$(menu_choice "$(i18n install_runner_menu)" --description "$(i18n help_runner_types)" \
            "1" "$(i18n help_ge_label)" \
            "2" "$(i18n help_gdk_label)" \
            "3" "$(i18n help_cachy_label)" \
            "4" "$(i18n help_em_label)" \
            "5" "$(i18n help_dw_label)" \
            "6" "$(i18n wine_vanilla_label)" \
            "7" "$(i18n wine_tkg_label)" \
            "0" "$(i18n back)")" || return
        case "$choice" in
            1) install_ge ;;
            2) install_gdk_menu ;;
            3) install_cachy ;;
            4) install_em ;;
            5) install_dw ;;
            6) install_wine vanilla ;;
            7) install_wine tkg ;;
            0|"") return ;;
        esac
    done
}

install_ge() {
    local requested="${1:-}" noninteractive="${2:-0}"
    require_net || return

    local tmp pages menu_file
    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/ge-list.XXXXXX")"
    pages="$tmp/releases.pages"

    clear
    echo "$(i18n loading_ge)"
    if ! fetch_ge_releases "$pages"; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n releases_fetch_failed "GE-Proton")"
        return
    fi

    menu_file="$tmp/menu.tsv"
    build_ge_menu "$pages" "$menu_file"


    if [ ! -s "$menu_file" ]; then
        rm -rf "$tmp"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n release_compatible_none "x86_64")"
        return
    fi

    local opts=()
    while IFS=$'\t' read -r tag tarurl sumurl; do
        local state
        if [ -d "$CUSTOM_DIR/${tag}-UMU" ]; then
            state="$(i18n state_installed_protected)"
        else
            state="$(i18n state_available)"
        fi
        opts+=("$tag" "$state")
    done < "$menu_file"
    opts+=("MANUAL" "Saisir un tag exact (ex: GE-Proton11-4)")

    local tag
    if [ -n "$requested" ]; then
        tag="${requested%-UMU}"
    elif command -v dialog >/dev/null 2>&1; then
        tag="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n install_ge_title)" \
            --menu "$(i18n help_ge_versions) | $([ "$TOOLBOX_LANGUAGE" = fr ] && printf 'Manettes Sony : GE-Proton 11-8 minimum recommandé.' || printf 'Sony controllers: GE-Proton 11-8+ recommended.')"  \
            24 96 17 "${opts[@]}")" || { rm -rf "$tmp"; return; }
    else
        clear
        cut -f1 "$menu_file"
        echo "MANUAL"
        echo
        printf "%s" "$(i18n version_to_install_prompt)"
        read -r tag
    fi
    [ -n "$tag" ] || { rm -rf "$tmp"; return; }

    local line tarurl sumurl tag_json
    if [ -n "$requested" ]; then
        if ! printf '%s' "$tag" | grep -Eq '^GE-Proton[0-9]+-[0-9]+$'; then rm -rf "$tmp"; msg "$(i18n tag_invalid)" "$(i18n ge_tag_expected)"; return 2; fi
        tag_json="$tmp/tag.json"
        if ! fetch_ge_tag "$tag" "$tag_json"; then rm -rf "$tmp"; msg "$(i18n release_not_found)" "$(i18n release_not_found_body "$tag")"; return 3; fi
        line="$(resolve_ge_tag "$tag" "$tag_json")"
    elif [ "$tag" = "MANUAL" ]; then
        tag="$(input_box "Version GE-Proton" "Saisissez le tag exact, par exemple GE-Proton11-4 :" "GE-Proton11-4")" || {
            rm -rf "$tmp"; return;
        }
        if ! printf '%s' "$tag" | grep -Eq '^GE-Proton[0-9]+-[0-9]+$'; then
            rm -rf "$tmp"
            msg "$(i18n tag_invalid)" "$(i18n ge_tag_expected)"
            return
        fi
        tag_json="$tmp/tag.json"
        if ! fetch_ge_tag "$tag" "$tag_json"; then
            rm -rf "$tmp"
            msg "$(i18n release_not_found)" "$(i18n release_not_found_body "$tag")"
            return
        fi
        line="$(resolve_ge_tag "$tag" "$tag_json")"
    else
        line="$(awk -F '\t' -v t="$tag" '$1==t {print; exit}' "$menu_file")"
    fi

    if ge_tag_blocked "$tag"; then
        rm -rf "$tmp"
        msg "$(i18n runner_unsupported)" "$(i18n ge_blocked "$tag")"
        return
    fi

    if [ -z "$line" ]; then
        rm -rf "$tmp"
        msg "$(i18n release_invalid)" "$(i18n archive_x64_missing "$tag")"
        return
    fi

    tarurl="$(printf '%s' "$line" | cut -f2)"
    sumurl="$(printf '%s' "$line" | cut -f3)"
    local target="$CUSTOM_DIR/${tag}-UMU"

    # IMMUTABLE POLICY: never touch an existing runner.
    if [ -e "$target" ]; then
        rm -rf "$tmp"
        if [ "$noninteractive" = "1" ] && verify_runner_manifest "$target"; then rm -rf "$tmp"; echo "already-installed: $tag-UMU"; return 0; fi
        msg "Runner protege" \
"$tag-UMU existe deja.

La Toolbox refuse volontairement toute reinstallation ou mise a niveau sur place.

Pour tester une nouvelle version, installez-la sous son propre numero de version.
Pour remplacer exceptionnellement ce runner, archivez-le d'abord depuis le menu de suppression."
        return
    fi

    if [ "$noninteractive" != "1" ] && ! yesno "$(i18n install_named "$tag-UMU")" "$(i18n install_confirm_basic "$target")"; then
        rm -rf "$tmp"
        return
    fi

    if ! ensure_umu_for_runner; then
        rm -rf "$tmp"
        return
    fi

    local stage="$RUNNER_STAGING_ROOT/${tag}-UMU.$(date '+%Y%m%d-%H%M%S').$$"
    mkdir -p "$stage/download" "$stage/extracted"
    local tarname sumname
    tarname="$(basename "$tarurl")"
    if [ -n "$sumurl" ]; then
        sumname="$(basename "$sumurl")"
    else
        sumname="$tag.sha512sum"
    fi

    clear
    echo "$(i18n downloading "$tag")"
    if ! curl -fL --progress-bar "$tarurl" -o "$stage/download/$tarname"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n download_failed)"
        return
    fi

    if [ -n "$sumurl" ]; then
        echo "$(i18n verify_upstream_sha512)"
        if ! curl -fsSL "$sumurl" -o "$stage/download/$sumname"; then
            rm -rf "$tmp" "$stage"
            msg "$(i18n runner_error "GE-Proton")" "$(i18n checksum_download_failed)"
            return
        fi
        if ! (cd "$stage/download" && sha512sum -c "$sumname" >>"$LOG" 2>&1); then
            rm -rf "$tmp" "$stage"
            msg "$(i18n runner_error "GE-Proton")" "$(i18n checksum_invalid_sha512)"
            return
        fi
        echo "$(i18n checksum_verified)"
    else
        log "WARNING checksum absent for $tag"
    fi

    echo "$(i18n extracting_staging)"
    if ! tar -xzf "$stage/download/$tarname" -C "$stage/extracted"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n extraction_failed)"
        return
    fi

    local extracted candidate
    extracted="$(find "$stage/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    if [ -z "$extracted" ] || [ ! -s "$extracted/proton" ] ||
       [ ! -s "$extracted/files/bin/wine" ] ||
       [ ! -s "$extracted/files/bin/wineserver" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n runner_unexpected_structure "GE-Proton")"
        return
    fi

    candidate="$stage/candidate"
    if ! mv -T "$extracted" "$candidate" || ! integration_target_ok "$candidate" ||
       ! cp -a --remove-destination "$OVERLAY/." "$candidate/"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n error)" "$(i18n extraction_failed)"
        return 1
    fi
    chmod +x "$candidate/proton" "$candidate/bin/wine" "$candidate/bin/wine64" \
        "$candidate/bin/wineserver" "$candidate/umu-batocera/umu-root-runner.py" 2>/dev/null || true

    mkdir -p "$candidate/umu-batocera"
    cat > "$candidate/umu-batocera/runner-info" <<EOF
RUNNER=$tag
RUNNER_FAMILY=GE-Proton
GE_PROTON=$tag
UMU_INTEGRATION=$INTEGRATION_VERSION
TOOLBOX_VERSION=$TOOLBOX_VERSION
INSTALL_SOURCE=github-release
SOURCE_URL=$tarurl
STATUS=experimental
INSTALLED_AT=$(date -Is 2>/dev/null || date)
EOF

    if ! write_manifest "$candidate"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n integrity_manifest_install_failed)"
        return
    fi

    # Re-check the staged candidate after hashing.
    if ! verify_runner_manifest "$candidate"; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n runner_changed_staging)"
        return
    fi

    # Atomic same-filesystem install. Refuse if target appeared in the meantime.
    if ! prepare_runtime_for_runner "$candidate"; then rm -rf "$tmp" "$stage"; return; fi

    if [ -e "$target" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_conflict)" "$(i18n install_target_conflict "$target")"
        return
    fi

    echo "$(i18n atomic_install "$tag-UMU")"
    if ! mv -T -n "$candidate" "$target" || [ -e "$candidate" ]; then
        rm -rf "$tmp" "$stage"
        msg "$(i18n runner_error "GE-Proton")" "$(i18n install_finalize_safe_failed)"
        return
    fi

    rm -rf "$tmp" "$stage"
    log "Installed immutable ${tag}-UMU"
    msg "$(i18n runner_installed_title)" "$(i18n ge_runner_installed_body "$tag-UMU")"
}

list_runners() {
    local out="" r
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        local r_state="$(runner_integrity_label "$CUSTOM_DIR/$r")"
        out="${out}${r}  [$r_state]\n"
    done <<< "$(installed_runners)"
    [ -n "$out" ] || out="(aucun runner UMU installe)"
    msg "$(i18n runner_list_title)" "$out"
}

# A redirected destination directory would update a different runner.
integration_target_ok() {
    local base="$1" dir
    for dir in "$base" "$base/bin" "$base/umu-batocera" "$base/umu-batocera/data"; do
        [ ! -L "$dir" ] || return 1
    done
    [ ! -L "$base/umu-batocera/runner-info" ] && [ ! -L "$base/umu-batocera/integrity.sha256" ]
}

upgrade_integration() {
    local auto="${1:-0}"
    local runners r base changed=0 skipped="" upgraded="" failed="" tmpstage
    runners="$(installed_runners)"
    [ -n "$runners" ] || { msg "$(i18n integration_title "$INTEGRATION_VERSION")" "$(i18n no_runner_installed)"; return; }

    if umu_process_active; then
        log "integration_upgrade=deferred reason=umu_process_activity"
        msg "$(i18n integration_title "$INTEGRATION_VERSION")" "$(i18n integration_upgrade_deferred)"
        return 2
    fi

    if [ "$auto" != "1" ]; then
        yesno "$(i18n integration_install_title "$INTEGRATION_VERSION")" "$(i18n integration_upgrade_prompt)" || return
    fi

    while IFS= read -r r; do
        [ -n "$r" ] || continue
        base="$CUSTOM_DIR/$r"
        if ! integration_target_ok "$base"; then
            skipped="$skipped$r : METADONNEES PARTAGEES (migration ignoree)\n"; continue
        fi
        if [ ! -s "$(runner_manifest_path "$base")" ]; then skipped="$skipped$r : NON MANAGE\n"; continue; fi
        if ! verify_runner_manifest "$base"; then skipped="$skipped$r : MODIFIE (refuse)\n"; continue; fi
        if runner_has_runtime_mount "$base"; then skipped="$skipped$r : PROTECTION RUNTIME ACTIVE/ORPHELINE (migration reportee)\n"; continue; fi

        tmpstage="$(mktemp -d "$base/.umu-integration.XXXXXX")" || { failed="$failed$r : impossible de creer le staging\n"; continue; }
        mkdir -p "$tmpstage/bin" "$tmpstage/umu-batocera/data"
        case "$r" in
            Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
                if ! cp "$ROOT/helpers/wine-toolmanifest.vdf" "$tmpstage/toolmanifest.vdf"; then
                    failed="$failed$r : toolmanifest.vdf\n"; rm -rf "$tmpstage"; continue
                fi ;;
        esac
        if ! cp -a "$OVERLAY/bin/wine" "$tmpstage/bin/wine" ||
           ! cp -a "$OVERLAY/bin/wine64" "$tmpstage/bin/wine64" ||
           ! cp -a "$OVERLAY/bin/wineserver" "$tmpstage/bin/wineserver" ||
           ! cp -a "$OVERLAY/umu-batocera/prefix-isolation.py" "$tmpstage/umu-batocera/prefix-isolation.py" ||
           ! cp -a "$OVERLAY/umu-batocera/runtime-prefix.py" "$tmpstage/umu-batocera/runtime-prefix.py" ||
           ! cp -a "$OVERLAY/umu-batocera/prefix-copy.py" "$tmpstage/umu-batocera/prefix-copy.py" ||
           ! cp -a "$OVERLAY/umu-batocera/direct-save.py" "$tmpstage/umu-batocera/direct-save.py" ||
           ! cp -a "$OVERLAY/umu-batocera/wine-entry.py" "$tmpstage/umu-batocera/wine-entry.py" ||
           ! cp -a "$OVERLAY/umu-batocera/umu-splash.py" "$tmpstage/umu-batocera/umu-splash.py" ||
           ! cp -a "$OVERLAY/umu-batocera/umu-root-runner.py" "$tmpstage/umu-batocera/umu-root-runner.py" ||
           ! cp -a "$OVERLAY/umu-batocera/umu-gameid-resolver.py" "$tmpstage/umu-batocera/umu-gameid-resolver.py" ||
           ! cp -a "$OVERLAY/umu-batocera/data/umu-database.csv" "$tmpstage/umu-batocera/data/umu-database.csv"; then
            failed="$failed$r : preparation des fichiers d'integration impossible\n"; rm -rf "$tmpstage"; continue
        fi
        mkdir -p "$base/umu-batocera/data"
        if ! { [ ! -f "$tmpstage/toolmanifest.vdf" ] || mv -fT "$tmpstage/toolmanifest.vdf" "$base/toolmanifest.vdf"; } ||
           ! mv -fT "$tmpstage/bin/wine" "$base/bin/wine" ||
           ! mv -fT "$tmpstage/bin/wine64" "$base/bin/wine64" ||
           ! mv -fT "$tmpstage/bin/wineserver" "$base/bin/wineserver" ||
           ! mv -fT "$tmpstage/umu-batocera/prefix-isolation.py" "$base/umu-batocera/prefix-isolation.py" ||
           ! mv -fT "$tmpstage/umu-batocera/runtime-prefix.py" "$base/umu-batocera/runtime-prefix.py" ||
           ! mv -fT "$tmpstage/umu-batocera/prefix-copy.py" "$base/umu-batocera/prefix-copy.py" ||
           ! mv -fT "$tmpstage/umu-batocera/direct-save.py" "$base/umu-batocera/direct-save.py" ||
           ! mv -fT "$tmpstage/umu-batocera/wine-entry.py" "$base/umu-batocera/wine-entry.py" ||
           ! mv -fT "$tmpstage/umu-batocera/umu-splash.py" "$base/umu-batocera/umu-splash.py" ||
           ! mv -fT "$tmpstage/umu-batocera/umu-root-runner.py" "$base/umu-batocera/umu-root-runner.py" ||
           ! mv -fT "$tmpstage/umu-batocera/umu-gameid-resolver.py" "$base/umu-batocera/umu-gameid-resolver.py" ||
           ! mv -fT "$tmpstage/umu-batocera/data/umu-database.csv" "$base/umu-batocera/data/umu-database.csv"; then
            failed="$failed$r : ecriture des fichiers d'integration impossible\n"; rm -rf "$tmpstage"; continue
        fi
        rm -rf "$tmpstage"
        chmod +x "$base/bin/wine" "$base/bin/wine64" "$base/bin/wineserver" "$base/umu-batocera/umu-root-runner.py" "$base/umu-batocera/wine-entry.py" 2>/dev/null || true
        if ! write_manifest "$base" || ! verify_runner_manifest "$base"; then failed="$failed$r : erreur manifest apres migration\n"; continue; fi
        if [ -f "$(runner_state_path "$base")" ]; then
            sed -i "s/^UMU_INTEGRATION=.*/UMU_INTEGRATION=$INTEGRATION_VERSION/" "$(runner_state_path "$base")" 2>/dev/null || true
            sed -i "s/^TOOLBOX_VERSION=.*/TOOLBOX_VERSION=$TOOLBOX_VERSION/" "$(runner_state_path "$base")" 2>/dev/null || true
        fi
        upgraded="$upgraded$r : v$INTEGRATION_VERSION OK\n"; changed=$((changed+1))
    done <<< "$runners"
    log "integration_upgrade=done changed=$changed"
    msg "$(i18n integration_title "$INTEGRATION_VERSION")" "$(i18n integration_upgrade_result "$changed" "${upgraded:-$(i18n none)}" "${skipped:-$(i18n none)}" "${failed:-$(i18n none)}" "$INTEGRATION_VERSION")"
}

scan_prefix_refs() {
    local p out total missing runner report=""
    p="$(input_box "$(i18n prefix_analysis)" "$(i18n prefix_scan_path)" "/userdata/roms/windows/")" || return
    [ -n "$p" ] || return
    if ! out="$(python3 -I "$OVERLAY/umu-batocera/prefix-isolation.py" --scan "$p" --runners "$CUSTOM_DIR" 2>>"$LOG")"; then
        msg "$(i18n scan_failed)" "$(i18n prefix_scan_error "$LOG")"
        return
    fi
    if [ -z "$out" ]; then
        msg "$(i18n prefix_analysis)" "$(i18n prefix_no_symlink)"
        return
    fi
    while read -r total missing runner; do
        report+="$(i18n prefix_scan_row "$runner" "$total" "$missing")"$'\n'
    done <<< "$out"
    msg "$(i18n cross_runner_refs)" "$(i18n cross_runner_report "$report" "$INTEGRATION_VERSION")"
}

runner_link_diagnostic() {
    local title choice p tmp status rc=0 report="$LOG_DIR/runner-links.log"
    local -a args=(--lang "$TOOLBOX_LANGUAGE" --runners "$CUSTOM_DIR")
    title="$(i18n runner_links_title)"
    choice="$(menu_choice "$title" --description "$(i18n runner_links_help)" \
        "1" "$(i18n runner_links_templates)" \
        "2" "$(i18n runner_links_game)" \
        "0" "$(i18n back)")" || return
    case "$choice" in
        1) ;;
        2)
            if command -v dialog >/dev/null 2>&1; then
                p="$(dialog --stdout --title "$(i18n runner_links_pick)" --fselect /userdata/roms/windows/ 20 86)" || return
            else
                p="$(input_box "$title" "$(i18n runner_links_pick)" "/userdata/roms/windows/")" || return
            fi
            [ -n "$p" ] || return
            args+=(--prefix "$p") ;;
        *) return ;;
    esac

    # Keep the last complete report visible while the next run is in progress.
    tmp="$(mktemp "$LOG_DIR/.runner-links.XXXXXX")" || {
        msg "$title" "$(i18n runner_links_write_error "$LOG_DIR")"
        return
    }
    if command -v dialog >/dev/null 2>&1; then
        dialog --title "$title" --infobox "$(i18n runner_links_running)" 7 82
    else
        printf '%s\n' "$(i18n runner_links_running)"
    fi
    python3 -IB "$ROOT/helpers/diagnose-runner-links.py" "${args[@]}" >"$tmp" 2>&1 || rc=$?
    case "$rc" in
        0) status="$(i18n runner_links_ok)" ;;
        1) status="$(i18n runner_links_alert)" ;;
        *) status="$(i18n runner_links_incomplete)" ;;
    esac
    if ! mv -fT -- "$tmp" "$report"; then
        msg "$title" "$(i18n runner_links_write_error "$LOG_DIR")"
        report="$tmp"
    fi
    log "runner_link_diagnostic rc=$rc report=$report"
    if command -v dialog >/dev/null 2>&1; then
        dialog --backtitle "$report" --exit-label "$(i18n back)" --title "$status" --scrollbar --textbox "$report" 26 96
    else
        printf '\n%s\n%s\n\n' "$status" "$report"
        cat -- "$report"
        pause
    fi
}

umu_process_active() {
    # Process-only check for operations that modify runner files.
    # Stale runtime mounts without a live process are handled separately.
    if pgrep -f '/userdata/system/umu/umu-run|umu-root-runner\.py|/userdata/system/wine/custom/(GE-Proton|GDK-Proton|Proton-CachyOS-|proton-EM-|dwproton-|Wine-Vanilla-|Wine-TKG-)[^ ]*-UMU/(bin/wine|proton|files/bin/wine|umu-batocera/wine-entry\.py)' >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

runner_has_runtime_mount() {
    local target="$1"
    findmnt -rn -o TARGET 2>/dev/null | grep -Fxq "$target"
}

orphan_runner_protections() {
    local r target opts report="" found=0
    if umu_process_active; then
        msg "$(i18n runtime_protections)" "$(i18n runtime_active_protected)"
        return 2
    fi
    while IFS= read -r r; do
        [ -n "$r" ] || continue; target="$CUSTOM_DIR/$r"
        if runner_has_runtime_mount "$target"; then
            opts="$(findmnt -rn -o OPTIONS -M "$target" 2>/dev/null || true)"
            case ",$opts," in *,ro,*) report="$report$r [RO]\n"; found=$((found+1)) ;; esac
        fi
    done <<< "$(installed_runners)"
    if [ "$found" -eq 0 ]; then msg "$(i18n runtime_protections)" "$(i18n runtime_no_orphan)"; return 0; fi
    if ! yesno "$(i18n runtime_orphans)" "$(i18n orphan_prompt "$found" "$report")"; then return 0; fi
    if umu_process_active; then msg "$(i18n cleanup_cancelled)" "$(i18n cleanup_cancelled_active)"; return 2; fi
    local cleaned=0 failed=""
    while IFS= read -r r; do
        [ -n "$r" ] || continue; target="$CUSTOM_DIR/$r"
        if runner_has_runtime_mount "$target"; then
            opts="$(findmnt -rn -o OPTIONS -M "$target" 2>/dev/null || true)"
            case ",$opts," in *,ro,*) if umount "$target" 2>>"$LOG"; then cleaned=$((cleaned+1)); log "orphan_runner_protection_unmounted=$target"; else failed="$failed$r\n"; fi ;; esac
        fi
    done <<< "$(installed_runners)"
    msg "$(i18n runtime_protections)" "$(i18n orphan_result "$cleaned" "${failed:-$(i18n none)}")"
}

runtime_protection_status() {
    local report="" r opts active=0
    umu_process_active && active=1 || true
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        if runner_has_runtime_mount "$CUSTOM_DIR/$r"; then
            opts="$(findmnt -rn -o OPTIONS -M "$CUSTOM_DIR/$r" 2>/dev/null || true)"
            case ",$opts," in
                *,ro,*) if [ "$active" -eq 1 ]; then report="$report[RO ACTIF] $r\n"; else report="$report[RO ORPHELIN] $r\n"; fi ;;
                *) report="$report[MONTAGE RW] $r\n" ;;
            esac
        else report="$report[normal] $r (sera protege RO au lancement UMU)\n"; fi
    done <<< "$(installed_runners)"
    if [ "$active" -eq 1 ]; then report="$report\nActivite UMU detectee : les protections RO sont attendues."; else report="$report\nAucune activite UMU detectee. Une ligne [RO ORPHELIN] peut etre nettoyee avec l'option Maintenance dediee."; fi
    msg "$(i18n runtime_protection)" "${report:-$(i18n no_umu_runner)}"
}

runner_required_appid() {
    local manifest="$1"
    [ -s "$manifest" ] || return 0
    grep -Eo '"require_tool_appid"[[:space:]]*"?[0-9]+"?' "$manifest" 2>/dev/null \
        | head -n1 \
        | grep -Eo '[0-9]+' \
        || true
}

runner_layout_ok() {
    case "${1##*/}" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU) wine_layout_ok "$1" ;;
        *) [ -s "$1/proton" ] && [ -x "$1/bin/wine" ] && [ -s "$1/files/bin/wine" ] ;;
    esac
}

verify_install() {
    local report="" r base integ appid runtime codename rdir opts active=0
    umu_process_active && active=1 || true

    if [ -s "$UMU_RUN" ] && umu_run_works; then
        report="$(i18n diag_umu_ok "$(umu_version)")\\n"
    elif [ -s "$UMU_RUN" ]; then
        report="$(i18n diag_umu_broken)\\n"
    else
        report="$(i18n diag_umu_missing)\\n"
    fi

    report="$report\\n$(i18n diag_runtime_section)\\n"
    local runtime_seen=""
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        base="$CUSTOM_DIR/$r"
        appid="$(runner_required_appid "$base/toolmanifest.vdf")"
        case "$appid" in
            1391110) codename="soldier"; runtime="steamrt2" ;;
            1628350) codename="sniper"; runtime="steamrt3" ;;
            4183110) codename="steamrt4"; runtime="steamrt4" ;;
            4185400) codename="steamrt4-arm64"; runtime="steamrt4-arm64" ;;
            "") report="$report$(i18n diag_runtime_none "$r")\\n"; continue ;;
            *) report="$report$(i18n diag_runtime_unknown "$r" "$appid")\\n"; continue ;;
        esac
        case " $runtime_seen " in *" $runtime "*) continue ;; esac
        runtime_seen="$runtime_seen $runtime"
        rdir="$UMU_DIR/home/.local/share/umu/$runtime"
        if [ -d "$rdir" ] && [ -s "$rdir/mtree.txt.gz" ] && [ -s "$rdir/VERSIONS.txt" ] && [ -d "$rdir/pressure-vessel" ] && [ -e "$rdir/_v2-entry-point" ]; then
            report="$report$(i18n diag_runtime_present "$runtime" "$codename")\\n"
        else
            report="$report$(i18n diag_runtime_incomplete "$runtime" "$codename")\\n"
        fi
    done <<< "$(installed_runners)"
    [ -n "$runtime_seen" ] || report="$report$(i18n diag_runtime_not_required)\\n"

    report="$report\\n$(i18n diag_runners_section)\\n"
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        base="$CUSTOM_DIR/$r"
        if ! runner_layout_ok "$base"; then
            report="$report$(i18n diag_runner_incomplete "$r")\\n"
            continue
        fi
        integ="$(runner_integrity_label "$base")"
        if runner_has_runtime_mount "$base"; then
            opts="$(findmnt -rn -o OPTIONS -M "$base" 2>/dev/null || true)"
            case ",$opts," in
                *,ro,*) [ "$active" -eq 1 ] && opts="$(i18n diag_mount_ro_active)" || opts="$(i18n diag_mount_ro_orphan)" ;;
                *) opts="$(i18n diag_mount_rw)" ;;
            esac
        else
            opts="$(i18n diag_mount_normal)"
        fi
        case "$integ" in
            "PROTEGE / OK") report="$report$(i18n diag_runner_ok "$r" "$opts")\\n" ;;
            "MODIFIE") report="$report$(i18n diag_runner_modified "$r" "$opts")\\n" ;;
            *) report="$report$(i18n diag_runner_unmanaged "$r" "$opts")\\n" ;;
        esac
    done <<< "$(installed_runners)"

    report="$report\\n$(i18n diag_footer "$LOG_DIR" "$RUNNER_LOG_DIR")"
    msg "$(i18n diagnostic_full)" "$report"
}

export_runner() {
    local runners choice base label export_dir archive tmp_size hash
    runners="$(installed_runners)"
    if [ -z "$runners" ]; then
        msg "$(i18n export_runner_title)" "$(i18n export_none)"
        return
    fi

    local opts=() r
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        opts+=("$r" "$(integrity_label_i18n "$CUSTOM_DIR/$r")")
    done <<< "$runners"

    if command -v dialog >/dev/null 2>&1; then
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n export_runner_title)" \
            --menu "$(i18n export_select_desc)" \
            22 100 14 "${opts[@]}")" || return
    else
        clear
        echo "==== $(i18n export_runner_title) ===="
        echo
        while IFS= read -r r; do
            [ -n "$r" ] && printf '%s  [%s]\n' "$r" "$(runner_integrity_label "$CUSTOM_DIR/$r")"
        done <<< "$runners"
        echo
        printf "%s" "$(i18n runner_to_export_prompt)"
        read -r choice
    fi
    [ -n "$choice" ] || return

    base="$CUSTOM_DIR/$choice"
    [ -d "$base" ] || { msg "$(i18n error)" "$(i18n runner_not_found "$choice")"; return; }
    label="$(runner_integrity_label "$base")"

    if [ "$label" = "MODIFIE" ]; then
        msg "$(i18n export_refused)" "$(i18n export_modified_body "$choice")"
        return
    fi

    if [ "$label" = "NON MANAGE" ]; then
        msg "$(i18n export_refused)" "$(i18n export_unmanaged_body "$choice")"
        return
    fi

    if ! verify_runner_manifest "$base"; then
        msg "$(i18n export_refused)" "$(i18n export_integrity_failed "$choice")"
        return
    fi

    if ! command -v xz >/dev/null 2>&1; then
        msg "$(i18n export_unavailable)" "$(i18n xz_missing)"
        return
    fi

    export_dir="/userdata/system/umu/exports"
    mkdir -p "$export_dir"
    archive="$export_dir/${choice}-$(date '+%Y%m%d-%H%M%S').tar.xz"

    if ! yesno "$(i18n confirm_export)" "$(i18n export_confirm_body "$choice" "$label" "$archive")"; then
        return
    fi

    log "Export start: $choice -> $archive"
    if tar -C "$CUSTOM_DIR" -cJf "$archive" -- "$choice" >>"$LOG" 2>&1; then
        if ! xz -t "$archive" >>"$LOG" 2>&1; then
            rm -f "$archive"
            msg "$(i18n export_failed)" "$(i18n export_xz_test_failed)"
            return
        fi
        tmp_size="$(du -h "$archive" 2>/dev/null | awk '{print $1}')"
        hash="$(sha256sum "$archive" | awk '{print $1}')"
        printf '%s  %s\n' "$hash" "$(basename "$archive")" > "${archive}.sha256"
        log "Export OK: $archive sha256=$hash"
        msg "$(i18n export_complete)" "$(i18n export_complete_body "$archive" "${tmp_size:-?}" "$hash" "$(basename "$archive")")"
    else
        rm -f "$archive" "${archive}.sha256"
        msg "$(i18n export_failed)" "$(i18n export_tar_failed "$LOG")"
    fi
}
create_tar_xz() {
    local parent="$1" name="$2" dest="$3" level="${4:--3}"
    local xz_opts="$level"
    if xz --help 2>&1 | grep -q -- '-T'; then
        xz_opts="-T0 $level"
    fi
    XZ_OPT="$xz_opts" tar -C "$parent" -cJf "$dest" -- "$name"
}

export_shareable_package() {
    local runners choice base label export_dir pkgroot pkgname work runner_archive archive hash size manifest appid runtime_variant runtime_src runtime_archive runtime_size
    # Keep the exported installer in sync with the runtime layout used by
    # umu-root-runner.py. A different Steam Runtime cannot be substituted.
    package_runtime_ok() {
        local dir="$1" platform name path
        case "$2" in
            steamrt2) platform=soldier ;;
            steamrt3) platform=sniper ;;
            steamrt4|steamrt4-arm64) platform=steamrt4 ;;
            *) return 1 ;;
        esac
        [ -d "$dir" ] && [ ! -L "$dir" ] || return 1
        for name in _v2-entry-point VERSIONS.txt mtree.txt.gz; do
            [ -f "$dir/$name" ] && [ -s "$dir/$name" ] && [ ! -L "$dir/$name" ] || return 1
        done
        [ -d "$dir/pressure-vessel" ] && [ ! -L "$dir/pressure-vessel" ] || return 1
        # UMU normally creates this relative link itself.
        if [ -L "$dir/umu" ]; then
            [ "$(readlink "$dir/umu")" = _v2-entry-point ] || return 1
        elif [ -e "$dir/umu" ]; then
            [ -f "$dir/umu" ] && [ -s "$dir/umu" ] || return 1
        fi
        [ ! -L "$dir/.installed.ok" ] && { [ ! -e "$dir/.installed.ok" ] || [ -f "$dir/.installed.ok" ]; } || return 1
        for path in "$dir/${platform}_platform_"*; do
            [ -d "$path" ] && [ ! -L "$path" ] && return 0
        done
        return 1
    }

    runners="$(installed_runners)"
    if [ -z "$runners" ]; then
        msg "$(i18n package_title)" "$(i18n package_none)"
        return
    fi

    local opts=() r
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        opts+=("$r" "$(integrity_label_i18n "$CUSTOM_DIR/$r")")
    done <<< "$runners"

    if command -v dialog >/dev/null 2>&1; then
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n package_create_title)" \
            --menu "$(i18n package_select_desc)" \
            22 105 14 "${opts[@]}")" || return
    else
        clear
        echo "==== $(i18n package_create_title) ===="
        echo
        while IFS= read -r r; do
            [ -n "$r" ] && printf '%s  [%s]\n' "$r" "$(runner_integrity_label "$CUSTOM_DIR/$r")"
        done <<< "$runners"
        echo
        printf "%s" "$(i18n runner_to_share_prompt)"
        read -r choice
    fi
    [ -n "$choice" ] || return

    base="$CUSTOM_DIR/$choice"
    if [[ "$choice" = */* || "$choice" = *$'\n'* ]] || ! grep -Fxq -- "$choice" <<< "$runners" ||
       [ ! -d "$base" ] || [ -L "$base" ] || [ -L "$base/umu-batocera" ] ||
       [ -L "$(runner_manifest_path "$base")" ] || [ -L "$base/toolmanifest.vdf" ]; then
        msg "$(i18n error)" "$(i18n runner_not_found "$choice")"
        return
    fi
    label="$(runner_integrity_label "$base")"
    if [ "$label" != "PROTEGE / OK" ] || ! runner_layout_ok "$base" || ! verify_runner_manifest "$base"; then
        msg "$(i18n export_refused)" "$(i18n package_unhealthy "$choice")"
        return
    fi
    if [ ! -f "$UMU_RUN" ] || [ ! -s "$UMU_RUN" ] || [ -L "$UMU_RUN" ]; then
        msg "$(i18n export_refused)" "$(i18n package_umu_missing)"
        return
    fi
    case "$choice" in
        Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
            if [ ! -s "$base/umu-batocera/umu-root-runner.py" ] || [ -L "$base/umu-batocera/umu-root-runner.py" ]; then
                msg "$(i18n export_refused)" "$(i18n package_unhealthy "$choice")"
                return
            fi
            wine_cli_version_ok || { msg "$(i18n export_refused)" "$(i18n wine_umu_version "$(umu_version)")"; return; } ;;
    esac
    manifest="$base/toolmanifest.vdf"
    [ -s "$manifest" ] || { msg "$(i18n export_refused)" "$(i18n package_manifest_missing)"; return; }
    appid="$(runner_required_appid "$manifest")"
    case "$appid" in
        1391110) runtime_variant="steamrt2" ;;
        1628350) runtime_variant="steamrt3" ;;
        4183110) runtime_variant="steamrt4" ;;
        4185400) runtime_variant="steamrt4-arm64" ;;
        *) msg "$(i18n export_refused)" "$(i18n package_runtime_appid_bad "${appid:-$(i18n none)}")"; return ;;
    esac
    runtime_src="$UMU_DIR/home/.local/share/umu/$runtime_variant"
    if ! package_runtime_ok "$runtime_src" "$runtime_variant"; then
        msg "$(i18n export_refused)" "$(i18n package_runtime_missing "$runtime_variant")"
        return
    fi
    runtime_size="$(du -sh "$runtime_src" 2>/dev/null | awk 'NR==1{print $1}')"
    command -v xz >/dev/null 2>&1 || { msg "$(i18n export_unavailable)" "$(i18n xz_missing)"; return; }

    export_dir="$UMU_DIR/exports"
    [ ! -L "$export_dir" ] && mkdir -p "$export_dir" || { msg "$(i18n export_failed)" "$(i18n update_tmp_failed)"; return; }
    pkgname="${choice}-Batocera-UMU-Package-$(date '+%Y%m%d-%H%M%S')"
    work="$(mktemp -d "$RUNNER_STAGING_ROOT/share-package.XXXXXX")" || { msg "$(i18n export_failed)" "$(i18n update_tmp_failed)"; return; }
    pkgroot="$work/$pkgname"
    mkdir -p "$pkgroot/payload" || { rm -rf "$work"; msg "$(i18n export_failed)" "$(i18n update_tmp_failed)"; return; }
    runner_archive="$pkgroot/payload/${choice}.tar.xz"
    runtime_archive="$pkgroot/payload/${runtime_variant}.tar.xz"

    yesno "$(i18n confirm_package)" "$(i18n package_confirm_body "$choice" "$label" "$runtime_variant" "$appid" "$runtime_size")" || { rm -rf "$work"; return; }

    clear
    echo "$(i18n package_compression_note)"
    echo
    echo "$(i18n compressing_runner)"
    if ! create_tar_xz "$CUSTOM_DIR" "$choice" "$runner_archive" "-3"; then
        rm -rf "$work"; msg "$(i18n error)" "$(i18n runner_compress_failed)"; return
    fi
    xz -t "$runner_archive" || { rm -rf "$work"; msg "$(i18n error)" "$(i18n runner_xz_failed)"; return; }
    echo "$(i18n compressing_runtime)"
    if ! create_tar_xz "$(dirname "$runtime_src")" "$runtime_variant" "$runtime_archive" "-3"; then rm -rf "$work"; msg "$(i18n error)" "$(i18n runtime_compress_failed)"; return; fi
    xz -t "$runtime_archive" || { rm -rf "$work"; msg "$(i18n error)" "$(i18n runtime_xz_failed)"; return; }
    if ! verify_runner_manifest "$base" || ! cp -- "$UMU_RUN" "$pkgroot/payload/umu-run" ||
       ! (cd "$pkgroot/payload" && sha256sum "${choice}.tar.xz" "${runtime_variant}.tar.xz" umu-run > SHA256SUMS); then
        rm -rf "$work"
        msg "$(i18n export_refused)" "$(i18n package_unhealthy "$choice")"
        return
    fi

    # Embed the exact pair and the Toolbox's checks. No installed Toolbox
    # or network connection is required on the receiving machine.
    if ! {
        printf '#!/bin/bash\nset -eu\nRUNNER=%q\nRUNTIME=%q\n' "$choice" "$runtime_variant" &&
        declare -f package_runtime_ok runner_layout_ok wine_layout_ok root_bridge umu_version wine_cli_version_ok \
            runner_info_dir runner_manifest_path manifest_files verify_runner_manifest &&
        cat <<'EOS'
BASE="$(cd "$(dirname "$0")" && pwd -P)"
PAYLOAD="$BASE/payload"
CUSTOM="/userdata/system/wine/custom"
UMU="/userdata/system/umu"
RUNTIMES="$UMU/home/.local/share/umu"
fail() { echo "ERREUR: $*" >&2; exit 1; }
absent() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
publish() {
    # mv -n can report success when the destination appeared during staging.
    mv -nT -- "$1" "$2" && absent "$1" || fail "Installation refusee sans remplacement de $2."
}
[ "$(id -u)" -eq 0 ] || fail "Lancez cet installateur en root."
for dir in /userdata/system /userdata/system/wine "$CUSTOM" "$UMU" "$UMU/backups" "$UMU/home" "$UMU/home/.local" "$UMU/home/.local/share" "$RUNTIMES" "$PAYLOAD"; do
    [ ! -L "$dir" ] || fail "Lien symbolique refuse: $dir"
done
absent "$CUSTOM/$RUNNER" || fail "Le runner $RUNNER existe deja. Installation annulee."
RT="$RUNTIMES/$RUNTIME"
if ! absent "$RT"; then
    package_runtime_ok "$RT" "$RUNTIME" || fail "Steam Runtime existant incomplet ou invalide: $RT"
fi
UMU_RUN="$UMU/umu-run"
if absent "$UMU_RUN"; then
    absent "$UMU/umu_run.py" || fail "umu_run.py existe deja, verifiez votre installation UMU."
    UMU_RUN="$PAYLOAD/umu-run"
fi
for file in "$UMU_RUN" "$PAYLOAD/umu-run" "$PAYLOAD/SHA256SUMS" "$PAYLOAD/$RUNNER.tar.xz" "$PAYLOAD/$RUNTIME.tar.xz"; do
    [ -f "$file" ] && [ -s "$file" ] && [ ! -L "$file" ] || fail "Fichier absent ou invalide: $file"
done
(cd "$PAYLOAD" && set -o pipefail && sha256sum "$RUNNER.tar.xz" "$RUNTIME.tar.xz" umu-run | cmp - SHA256SUMS) || fail "Sommes SHA256 du package incorrectes."
mkdir -p "$CUSTOM" "$UMU/backups" "$RUNTIMES"
STAGE="$(mktemp -d "$CUSTOM/.umu-package.XXXXXX")"
RTSTAGE=""
CLI=""
trap 'rm -rf -- "$STAGE" "$RTSTAGE"; rm -f -- "$CLI"' EXIT
echo "Preparation et verification de $RUNNER..."
tar -xJf "$PAYLOAD/$RUNNER.tar.xz" -C "$STAGE" -- "$RUNNER"
OVERLAY="$STAGE/$RUNNER"
MAN="$OVERLAY/umu-batocera/integrity.sha256"
[ -d "$OVERLAY" ] && [ ! -L "$OVERLAY" ] && [ ! -L "$OVERLAY/umu-batocera" ] &&
    [ -f "$MAN" ] && [ ! -L "$MAN" ] && runner_layout_ok "$OVERLAY" || fail "Runner incomplet."
verify_runner_manifest "$OVERLAY" || fail "Integrite du runner incorrecte."
case "$RUNNER" in
    Wine-Vanilla-*-UMU|Wine-TKG-*-UMU)
        [ ! -L "$(root_bridge)" ] && wine_cli_version_ok || fail "Wine necessite UMU 1.4 ou ulterieur. Mettez UMU a jour." ;;
esac
if absent "$RT"; then
    RTSTAGE="$(mktemp -d "$RUNTIMES/.umu-package.XXXXXX")"
    tar -xJf "$PAYLOAD/$RUNTIME.tar.xz" -C "$RTSTAGE" -- "$RUNTIME"
    NEW="$RTSTAGE/$RUNTIME"
    package_runtime_ok "$NEW" "$RUNTIME" || fail "Steam Runtime du package invalide."
    if absent "$NEW/umu"; then ln -s _v2-entry-point "$NEW/umu"; fi
    printf 'ok\n' > "$NEW/.installed.ok"
    publish "$NEW" "$RT"
else
    package_runtime_ok "$RT" "$RUNTIME" || fail "Steam Runtime existant invalide."
    echo "Conservation du Steam Runtime $RUNTIME existant."
fi
if [ "$UMU_RUN" = "$PAYLOAD/umu-run" ]; then
    CLI="$(mktemp "$UMU/.umu-run.XXXXXX")"
    cp -- "$UMU_RUN" "$CLI"
    chmod 755 "$CLI"
    publish "$CLI" "$UMU/umu-run"
    ln -sT umu-run "$UMU/umu_run.py"
fi
publish "$OVERLAY" "$CUSTOM/$RUNNER"
echo "Installation terminee. Runner disponible dans $CUSTOM/$RUNNER"
EOS
    } > "$pkgroot/install.sh"; then
        rm -rf "$work"; msg "$(i18n export_failed)" "$(i18n package_final_failed)"; return
    fi
    chmod +x "$pkgroot/install.sh"

    cat > "$pkgroot/README-FR.txt" <<EOF
BATOCERA - PACKAGE PARTAGEABLE $choice
========================================

Ce package installe le runner $choice, UMU (umu-run) et son Steam Runtime requis ($runtime_variant).
Aucune connexion Internet n'est necessaire pour l'installation : tous les composants requis sont inclus dans le package.

INSTALLATION
------------
1. Copier ce dossier/package dans /userdata/system/ (via \\\\BATOCERA\\share\\system par exemple).
2. Ouvrir un terminal ou SSH en root.
3. Entrer dans le dossier extrait puis lancer :
     chmod +x install.sh
     ./install.sh
4. Si UMU est deja installe, l'installation existante est conservee.
5. Sinon, la copie umu-run incluse dans le package est installee automatiquement.
6. Le Steam Runtime ($runtime_variant) est installe hors ligne s'il manque. Un runtime local valide est conserve.
7. Le runner apparait ensuite dans les choix Wine/Windows de Batocera sous le nom : $choice

COMPATIBILITE
-------------
- jeux .pc
- prefixes .wine
- jeux .wsquashfs
- wine-bottles / sauvegardes externes

IMPORTANT
---------
L'installation s'arrete si le runner existe deja ou si le Steam Runtime local est incomplet.
Wine Vanilla et Wine TKG exigent UMU 1.4 ou ulterieur.
Le runner contient l'integration Batocera/UMU v$INTEGRATION_VERSION et son manifest d'integrite.
Les runners UMU sont proteges en lecture seule pendant les lancements UMU afin qu'un prefixe reutilise avec plusieurs versions de Proton ou Wine ne puisse pas modifier un autre runner.
Les runners standards Batocera (Proton, Wine-TKG, Kron4ek...) ne sont pas remplaces par ce package.

Pour gerer, mettre a jour, diagnostiquer et exporter des runners, utilisez UMU Runner Toolbox v$TOOLBOX_VERSION ou ulterieure.
EOF

    cat > "$pkgroot/README-EN.txt" <<EOF
BATOCERA - SHAREABLE PACKAGE $choice
========================================

This package installs the $choice runner, UMU (umu-run) and its required Steam Runtime ($runtime_variant).
No Internet connection is required for installation: all required components are included in the package.

INSTALLATION
------------
1. Copy this folder/package into /userdata/system/ (for example through \\\\BATOCERA\\share\\system).
2. Open a terminal or SSH session as root.
3. Enter the extracted folder and run:
     chmod +x install.sh
     ./install.sh
4. If UMU is already installed, the existing installation is preserved.
5. Otherwise, the umu-run copy bundled in this package is installed automatically.
6. Steam Runtime ($runtime_variant) is installed offline if missing. A valid local runtime is preserved.
7. The runner will then appear in Batocera's Wine/Windows runner list as: $choice

COMPATIBILITY
-------------
- .pc games
- .wine prefixes
- .wsquashfs games
- wine-bottles / external saves

IMPORTANT
---------
Installation stops if the runner already exists or the local Steam Runtime is incomplete.
Wine Vanilla and Wine TKG require UMU 1.4 or later.
The runner contains Batocera/UMU integration v$INTEGRATION_VERSION and its integrity manifest.
UMU runners are protected read-only during UMU launches so that a prefix reused across multiple Proton or Wine versions cannot modify another runner.
Standard Batocera runners (Proton, Wine-TKG, Kron4ek...) are not replaced by this package.

To manage, update, diagnose and export runners, use UMU Runner Toolbox v$TOOLBOX_VERSION or later.
EOF

    archive="$export_dir/${pkgname}.tar.xz"
    echo "$(i18n creating_final_package)"
    if (cd "$pkgroot" && sha256sum install.sh README-FR.txt README-EN.txt payload/* > SHA256SUMS) &&
       create_tar_xz "$work" "$pkgname" "$work/$pkgname.tar.xz" "-0" && xz -t "$work/$pkgname.tar.xz" &&
       (cd "$work" && sha256sum "$pkgname.tar.xz" > "$pkgname.tar.xz.sha256") &&
       [ ! -e "${archive}.sha256" ] && [ ! -L "${archive}.sha256" ] &&
       mv -nT -- "$work/$pkgname.tar.xz" "$archive" && [ ! -e "$work/$pkgname.tar.xz" ] &&
       mv -nT -- "$work/$pkgname.tar.xz.sha256" "${archive}.sha256" && [ ! -e "$work/$pkgname.tar.xz.sha256" ]; then
        hash="$(awk '{print $1}' "${archive}.sha256")"; size="$(du -h "$archive" | awk '{print $1}')"
        rm -rf "$work"
        msg "$(i18n package_complete)" "$(i18n package_created "$archive" "$size" "$hash")"
    else
        rm -rf "$work"; msg "$(i18n export_failed)" "$(i18n package_final_failed)"
    fi
}


delete_installed_runner() {
    local runners choice r
    if umu_uninstall_active; then
        msg "$(i18n deletion_refused)" "$(i18n delete_active)"
        return
    fi
    runners="$(installed_runners)"
    if [ -z "$runners" ]; then
        msg "$(i18n delete_runner_title)" "$(i18n delete_none)"
        return
    fi
    local opts=()
    while IFS= read -r r; do
        [ -n "$r" ] && opts+=("$r" "$(integrity_label_i18n "$CUSTOM_DIR/$r")")
    done <<< "$runners"
    if command -v dialog >/dev/null 2>&1; then
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n delete_runner_title)" --menu \
            "$(i18n delete_select_desc)" \
            26 100 15 "${opts[@]}")" || return
    else
        clear
        printf '%s\n' "$runners"
        echo
        printf "%s" "$(i18n runner_to_delete_prompt)"
        read -r choice
    fi
    [ -n "$choice" ] || return
    if ! grep -Fxq -- "$choice" <<< "$runners" || [ -L "$CUSTOM_DIR/$choice" ] ||
       [ ! -d "$CUSTOM_DIR/$choice" ] || runner_has_runtime_mount "$CUSTOM_DIR/$choice"; then
        msg "$(i18n error)" "$(i18n runner_not_found "$choice")"
        return
    fi
    yesno "$(i18n confirm_delete)" "$(i18n delete_confirm_body "$CUSTOM_DIR/$choice")" || return
    if umu_uninstall_active || runner_has_runtime_mount "$CUSTOM_DIR/$choice"; then
        msg "$(i18n deletion_refused)" "$(i18n delete_active)"
        return
    fi
    if rm -rf --one-file-system "$CUSTOM_DIR/$choice"; then
        log "Runner deleted by user: $choice"
        msg "$(i18n runner_deleted)" "$(i18n runner_deleted_body "$choice")"
    else
        msg "$(i18n error)" "$(i18n delete_failed "$choice" "$LOG")"
    fi
}

export_menu() {
    while true; do
        local choice
        choice="$(menu_choice "$(i18n export_menu_title)" --description "$(i18n help_export)" \
            "1" "$(i18n export_menu_package)" \
            "2" "$(i18n export_menu_runner)" \
            "0" "$(i18n back)")" || return
        case "$choice" in
            1) export_shareable_package ;;
            2) export_runner ;;
            0|"") return ;;
        esac
    done
}


human_bytes() {
    local bytes="${1:-0}"
    awk -v b="$bytes" 'BEGIN {
        split("o Ko Mo Go To", u, " "); i=1;
        while (b >= 1024 && i < 5) { b/=1024; i++ }
        if (i == 1) printf "%.0f %s", b, u[i]; else printf "%.1f %s", b, u[i]
    }'
}

dir_bytes() {
    local d="$1" n
    [ -d "$d" ] || { echo 0; return; }
    n="$(du -sb "$d" 2>/dev/null | awk 'NR==1{print $1}')"
    case "$n" in ''|*[!0-9]*) n=0 ;; esac
    echo "$n"
}

clear_dir_contents() {
    local d="$1"
    [ -d "$d" ] || { mkdir -p "$d"; return; }
    find "$d" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
}

umu_game_active() {
    if [ "${UMU_RUNTIME_CLEANER_LOCKED:-0}" != 1 ] && [ -f "$UMU_DIR/.materialized-prefix.lock" ] &&
       ! flock -n "$UMU_DIR/.materialized-prefix.lock" true; then
        return 0
    fi
    if [ -f "$ROOT/overlay/umu-batocera/runtime-prefix.py" ] &&
       ! python3 "$ROOT/overlay/umu-batocera/runtime-prefix.py" check-idle >/dev/null 2>&1; then
        return 0
    fi
    # Never clean while UMU itself, our bridge, or an alias under merged-prefixes
    # is in use. The cleaner intentionally prefers a false positive to deleting
    # data belonging to a running game.
    if umu_process_active; then
        return 0
    fi
    if command -v findmnt >/dev/null 2>&1 && findmnt -rn 2>/dev/null | grep -Eq '/userdata/system/umu/(merged-prefixes|materialized-prefixes|gameviews|test7-prefixes|test7-gameviews)/'; then
        return 0
    fi
    return 1
}

runtime_recovery_notice() (
    local helper="$ROOT/helpers/runtime-recovery.py" report fingerprint previous
    [ -f "$helper" ] || return 0
    fingerprint="$(python3 "$helper" fingerprint 2>>"$LOG")" || return 0
    [ -n "$fingerprint" ] || return 0
    previous="$(cat "$UMU_DIR/runtime-prefix-state/notice.sha256" 2>/dev/null)"
    [ "$fingerprint" != "$previous" ] || return 0
    report="$(python3 "$helper" list 2>>"$LOG")" || return 0
    report="$(printf '%s\n' "$report" | cut -f2- | head -n 5)"
    if yesno "$(i18n runtime_recovery_title)" "$(i18n runtime_recovery_prompt "$report")"; then
        runtime_recovery_menu
    fi
    printf '%s\n' "$fingerprint" >"$UMU_DIR/runtime-prefix-state/notice.sha256"
)

runtime_recovery_menu() {
    local helper="$ROOT/helpers/runtime-recovery.py" entries identity label choice detail_text description reason summary index action_error
    local -a options details identities
    while true; do
        entries="$(python3 "$helper" list 2>>"$LOG")" || {
            msg "$(i18n runtime_recovery_title)" "$(i18n runtime_recovery_busy)"; return;
        }
        [ -n "$entries" ] || { msg "$(i18n runtime_recovery_title)" "$(i18n runtime_recovery_empty)"; return; }
        options=(); identities=()
        while IFS=$'\t' read -r identity label; do
            identities+=("$identity")
            options+=("${#identities[@]}" "$label")
        done <<<"$entries"
        choice="$(menu_choice "$(i18n runtime_recovery_title)" --description "$(i18n runtime_recovery_choose)" \
            "${options[@]}" "0" "$(i18n back)")" || return 0
        [ -n "$choice" ] && [ "$choice" != 0 ] || return 0
        identity=""
        for index in "${!identities[@]}"; do
            if [ "$choice" = "$((index + 1))" ]; then identity="${identities[$index]}"; break; fi
        done
        [ -n "$identity" ] || continue
        detail_text="$(python3 "$helper" details "$identity" 2>>"$LOG")" || {
            msg "$(i18n error)" "$(i18n runtime_recovery_failed)"; continue;
        }
        mapfile -t details <<<"$detail_text"
        [ "${#details[@]}" -eq 10 ] || continue
        [ "${details[5]}" != - ] || details[5]="$(i18n runtime_recovery_unknown_runner)"
        case "${details[6]}" in
            persistence-failed:*) reason="$(i18n runtime_recovery_reason_failed "${details[6]#*:}")" ;;
            legacy-untracked) reason="$(i18n runtime_recovery_reason_legacy)" ;;
            source-changed|unverified-source) reason="$(i18n runtime_recovery_reason_changed)" ;;
            direct-save-sync-failed) reason="$(i18n runtime_recovery_reason_direct)" ;;
            interrupted-or-unsynchronized) reason="$(i18n runtime_recovery_reason_interrupted)" ;;
            *) reason="$(i18n runtime_recovery_reason_unknown)" ;;
        esac
        description="$(i18n runtime_recovery_details "${details[0]}" "${details[3]}" "${details[4]}" \
            "${details[5]}" "$reason" "${details[1]}" "${details[2]}" "${details[8]}")"
        summary="$(i18n runtime_recovery_summary "${details[0]}" "${details[3]}" "$reason")"
        choice="$(menu_choice "$(i18n runtime_recovery_title)" --description "$summary" \
            "1" "$(i18n runtime_recovery_inspect)" "2" "$(i18n runtime_recovery_resume)" \
            "3" "$(i18n runtime_recovery_discard)" \
            "0" "$(i18n back)")" || continue
        case "$choice" in
            1) msg "$(i18n runtime_recovery_inspect)" "$description" ;;
            2) if [ "${details[7]}" = 1 ]; then
                   msg "$(i18n runtime_recovery_resume)" "$(i18n runtime_recovery_resume_body "${details[0]}" "${details[5]}")"
               else
                   msg "$(i18n runtime_recovery_resume)" "$(i18n runtime_recovery_manual "${details[2]}")"
               fi ;;
            3) if yesno "$(i18n runtime_recovery_discard)" \
                   "$(i18n runtime_recovery_confirm "${details[0]}" "${details[3]}" "${details[2]}")"; then
                   if action_error="$(python3 "$helper" discard "$identity" 2>&1)"; then
                       msg "$(i18n runtime_recovery_title)" "$(i18n runtime_recovery_removed)"
                   else
                       log "$action_error"
                       msg "$(i18n error)" "$(i18n runtime_recovery_failed)\n\n$action_error"
                   fi
               fi ;;
        esac
    done
}

clean_umu_runtime_data() (
    mkdir -p "$UMU_DIR"
    exec 8>"$UMU_DIR/.materialized-prefix.lock" || return
    if ! flock -n 8; then
        msg "$(i18n cleanup_refused)" "$(i18n cleanup_active)"
        return
    fi
    UMU_RUNTIME_CLEANER_LOCKED=1
    clean_umu_runtime_data_locked
)

clean_umu_runtime_data_locked() {
    local compat="$UMU_DIR/compatdata"
    local merged="$UMU_DIR/merged-prefixes"
    local materialized="$UMU_DIR/materialized-prefixes"
    local gameviews="$UMU_DIR/gameviews"
    local legacy_prefixes="$UMU_DIR/test7-prefixes"
    local legacy_gameviews="$UMU_DIR/test7-gameviews"
    local mesa="$UMU_DIR/cache/mesa_shader_cache"
    local radv="$UMU_DIR/cache/radv_builtin_shaders"
    local cb mb mat_b gv_b legacy_p_b legacy_g_b mesa_b radv_b total_game total_gpu total_game_h total_gpu_h report

    if umu_game_active; then
        msg "$(i18n cleanup_refused)" "$(i18n cleanup_active)"
        return
    fi

    # Bulk runtime cleanup must not silently include unsynchronized copies.
    # Review/discard those one by one in the dedicated menu first.
    local recovery_report
    recovery_report="$(python3 "$ROOT/overlay/umu-batocera/runtime-prefix.py" report 2>>"$LOG")" || {
        msg "$(i18n cleanup_refused)" "$(i18n runtime_recovery_failed)"; return;
    }
    if [ -n "$recovery_report" ]; then
        msg "$(i18n cleanup_refused)" "$(i18n runtime_recovery_bulk_protected)"
        return
    fi

    mkdir -p "$compat" "$merged" "$materialized" "$gameviews"
    cb="$(dir_bytes "$compat")"
    mb="$(dir_bytes "$merged")"
    mat_b="$(dir_bytes "$materialized")"
    gv_b="$(dir_bytes "$gameviews")"
    legacy_p_b="$(dir_bytes "$legacy_prefixes")"
    legacy_g_b="$(dir_bytes "$legacy_gameviews")"
    total_game=$((cb + mb + mat_b + gv_b + legacy_p_b + legacy_g_b))
    total_game_h="$(human_bytes "$total_game")"
    mesa_b="$(dir_bytes "$mesa")"
    radv_b="$(dir_bytes "$radv")"
    total_gpu=$((mesa_b + radv_b))
    total_gpu_h="$(human_bytes "$total_gpu")"

    report="$(i18n cleanup_analysis_body \
        "$(human_bytes "$cb")" \
        "$(human_bytes "$mb")" \
        "$(human_bytes "$mat_b")" \
        "$(human_bytes "$gv_b")" \
        "$(human_bytes "$((legacy_p_b + legacy_g_b))")" \
        "$total_game_h" \
        "$(human_bytes "$mesa_b")" \
        "$(human_bytes "$radv_b")" \
        "$total_gpu_h")"
    msg "$(i18n cleanup_analysis)" "$report"

    if [ "$total_game" -gt 0 ]; then
        if yesno "$(i18n cleanup_runtime_title)" "$(i18n cleanup_runtime_prompt "$compat" "$merged" "$materialized" "$gameviews" "${total_game_h}")"; then
            if umu_game_active; then
                msg "$(i18n cleanup_cancelled)" "$(i18n cleanup_race)"
                return
            fi
            clear_dir_contents "$compat"
            clear_dir_contents "$merged"
            clear_dir_contents "$materialized"
            clear_dir_contents "$gameviews"
            clear_dir_contents "$legacy_prefixes"
            clear_dir_contents "$legacy_gameviews"
            log "umu_cleanup_game_data=done bytes_before=$total_game"
            msg "$(i18n cleanup_done)" "$(i18n cleanup_done_body "${total_game_h}")"
        fi
    else
        msg "$(i18n cleanup_done)" "$(i18n cleanup_empty)"
    fi

    # Shader caches are reconstructible but deliberately opt-in: deleting them
    # can cause shader recompilation/stutter on subsequent launches.
    if [ "$total_gpu" -gt 0 ] && yesno "$(i18n gpu_cache_title)" "$(i18n gpu_cache_prompt "${total_gpu_h}")"; then
        if umu_game_active; then
            msg "$(i18n gpu_cache_kept)" "$(i18n gpu_cache_active)"
            return
        fi
        clear_dir_contents "$mesa"
        clear_dir_contents "$radv"
        log "umu_cleanup_gpu_cache=done bytes_before=$total_gpu"
        msg "$(i18n gpu_cache_done)" "$(i18n gpu_cache_done_body "${total_gpu_h}")"
    fi
}

toolbox_files_cleanup() {
    if [ -x /userdata/system/scripts/umu-runner-guard.sh ]; then
        /userdata/system/scripts/umu-runner-guard.sh gameStop windows || true
    fi
    rm -f /userdata/system/scripts/umu-runner-guard.sh
    rm -rf -- "$ROOT" "$OLD_ROOT"
    rm -f -- "$PORT" "$PORT_KEYS"
}

umu_uninstall_active() {
    if umu_process_active; then
        return 0
    fi
    if command -v findmnt >/dev/null 2>&1 && findmnt -rn 2>/dev/null | grep -Eq '/userdata/system/umu/(merged-prefixes|materialized-prefixes|gameviews|test7-prefixes|test7-gameviews|compatdata)|/userdata/system/wine/custom/(GE-Proton|GDK-Proton|Proton-CachyOS-|proton-EM-|dwproton-|Wine-Vanilla-|Wine-TKG-)[^ ]*-UMU'; then
        return 0
    fi
    return 1
}

uninstall_toolbox_only() {
    if umu_game_active; then
        msg "$(i18n uninstall_refused)" "$(i18n uninstall_active)"
        return
    fi
    yesno "$(i18n uninstall_toolbox_title)" "$(i18n uninstall_toolbox_prompt)" || return
    if false; then
        return
    fi
    toolbox_files_cleanup
    log "toolbox_uninstall=toolbox_only"
    msg "$(i18n uninstall_toolbox_done)" "$(i18n uninstall_toolbox_done_body)"
}

uninstall_umu_and_runners() {
    local runners
    runners="$(installed_runners)"
    if umu_uninstall_active; then
        msg "$(i18n uninstall_refused)" "$(i18n uninstall_active_runner)"
        return
    fi
    if [ -n "$runners" ]; then
        runners="$(printf '%s\n' "$runners" | sed 's/^/- /')"
    else
        runners="$(i18n no_umu_runner_detected)"
    fi
    yesno "$(i18n uninstall_umu_title)" "$(i18n uninstall_umu_prompt "$runners")" || return
    if false; then
        return
    fi
    if umu_uninstall_active; then
        msg "$(i18n uninstall_cancelled)" "$(i18n uninstall_race)"
        return
    fi
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        rm -rf --one-file-system "$CUSTOM_DIR/$r"
    done <<< "$(installed_runners)"
    if [ -d "$UMU_DIR" ]; then
        find "$UMU_DIR" -mindepth 1 -maxdepth 1 ! -name "$(basename "$ROOT")" -exec rm -rf -- {} +
    fi
    mkdir -p "$UMU_DIR"
    log "umu_uninstall=umu_and_runners"
    msg "$(i18n uninstall_umu_done)" "$(i18n uninstall_umu_done_body)"
}

uninstall_everything() {
    if umu_uninstall_active; then
        msg "$(i18n uninstall_refused)" "$(i18n delete_active)"
        return
    fi
    yesno "$(i18n uninstall_complete_title)" "$(i18n uninstall_complete_prompt)" || return
    if false; then
        return
    fi
    if umu_uninstall_active; then
        msg "$(i18n uninstall_cancelled)" "$(i18n uninstall_race)"
        return
    fi
    while IFS= read -r r; do
        [ -n "$r" ] || continue
        rm -rf --one-file-system "$CUSTOM_DIR/$r"
    done <<< "$(installed_runners)"
    toolbox_files_cleanup
    if [ -d "$UMU_DIR" ]; then
        rm -rf -- "$UMU_DIR"
    fi
    log "uninstall=complete"
    msg "$(i18n uninstall_complete_title)" "$(i18n uninstall_complete_done)"
}

uninstall_menu() {
    while true; do
        local choice
        choice="$(menu_choice "$(i18n uninstall_menu)" --description "$(i18n help_uninstall)" \
            "1" "$(i18n uninstall_toolbox_only)" \
            "2" "$(i18n uninstall_umu_all)" \
            "3" "$(i18n uninstall_all)" \
            "0" "$(i18n back)")" || return
        case "$choice" in
            1) uninstall_toolbox_only ;;
            2) uninstall_umu_and_runners ;;
            3) uninstall_everything ;;
            0|"") return ;;
        esac
    done
}


clean_umu_logs() {
    local tb rb total f tb_h rb_h total_h
    if umu_game_active; then
        msg "$(i18n log_cleanup_refused)" "$(i18n log_cleanup_active)"
        return
    fi
    mkdir -p "$LOG_DIR" "$RUNNER_LOG_DIR"
    tb="$(dir_bytes "$LOG_DIR")"
    rb="$(dir_bytes "$RUNNER_LOG_DIR")"
    total=$((tb + rb))
    if [ "$total" -le 0 ]; then
        msg "$(i18n log_cleanup)" "$(i18n log_cleanup_empty)"
        return
    fi
    tb_h="$(human_bytes "$tb")"
    rb_h="$(human_bytes "$rb")"
    total_h="$(human_bytes "$total")"
    yesno "$(i18n clean_logs_title)" "$(i18n clean_logs_prompt "$tb_h" "$rb_h" "$total_h")" || return
    find "$RUNNER_LOG_DIR" -mindepth 1 -maxdepth 1 -type f -name "*.log" -delete 2>/dev/null || true
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        [ "$f" = "$LOG" ] && continue
        rm -f -- "$f" 2>/dev/null || true
    done < <(find "$LOG_DIR" -mindepth 1 -maxdepth 1 -type f -name "*.log" -print 2>/dev/null)
    log "umu_logs_cleanup=done bytes_before=$total"
    msg "$(i18n log_cleanup)" "$(i18n log_cleanup_done "$total_h")"
}

associate_game() {
    local helper="$ROOT/umu-gameid-manager.py" title="$1" path="$2" tab candidates choice selected idx cscore ctitle gameid cstores store storeopts
    tab="$(printf '\t')"
    candidates="$(mktemp "$RUNNER_STAGING_ROOT/gameid-candidates.XXXXXX")" || return
    python3 "$helper" candidates --title "$title" --limit 12 > "$candidates" || { rm -f "$candidates"; msg "$(i18n error)" "$(i18n gameid_search_failed)"; return; }
    [ -s "$candidates" ] || { rm -f "$candidates"; msg "$(i18n gameid_no_match)" "$(i18n gameid_no_candidate "$title")"; return; }
    if command -v dialog >/dev/null 2>&1; then
        local copts=() ci
        while IFS="$tab" read -r ci cscore ctitle gameid cstores; do
            [ -n "$ci" ] && [ -n "$ctitle" ] || continue
            copts+=("$ci" "$ctitle  [$gameid]  score=$cscore")
        done < "$candidates"
        choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n matches_title)" --menu "$(i18n matches_prompt "$title")" 32 110 18 "${copts[@]}")" || { rm -f "$candidates"; return; }
    else
        cat "$candidates"; printf "\n%s" "$(i18n number_prompt)"; read -r choice
    fi
    selected="$(awk -F "$tab" -v n="$choice" '$1==n {print; exit}' "$candidates")"; rm -f "$candidates"
    [ -n "$selected" ] || return
    IFS="$tab" read -r idx cscore ctitle gameid cstores <<< "$selected"
    store=""
    if [ -n "$cstores" ]; then
        IFS=',' read -r -a storeopts <<< "$cstores"
        if [ "${#storeopts[@]}" -eq 1 ]; then store="${storeopts[0]}"
        elif command -v dialog >/dev/null 2>&1; then
            local sopts=() st
            for st in "${storeopts[@]}"; do [ -n "$st" ] && sopts+=("$st" "$st"); done
            store="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n choose_store)" --menu "$(i18n choose_store_prompt "$ctitle" "$gameid")" 24 100 14 "${sopts[@]}")" || return
        else printf "%b" "$(i18n stores_console_prompt "$cstores")"; read -r store; fi
    fi
    if python3 "$helper" set --path "$path" --title "$title" --gameid "$gameid" --store "$store"; then
        log "gameid_override=set title=$title matched_title=$ctitle score=$cscore gameid=$gameid store=$store"
        msg "$(i18n association_saved)" "$(i18n gameid_saved_body "$title" "$ctitle" "$cscore" "$gameid" "$store")"
    else msg "$(i18n error)" "$(i18n association_save_failed)"; fi
}

global_game_scan() {
    local helper="$ROOT/umu-gameid-manager.py" scan tab kind total clear ambiguous none overrides list choice selected idx status score title path best gid remaining
    tab="$(printf '\t')"; scan="$(mktemp "$RUNNER_STAGING_ROOT/gameid-scan.XXXXXX")" || return
    clear; echo "$(i18n scanning_windows_games)"
    python3 "$helper" scan > "$scan" || { rm -f "$scan"; msg "$(i18n scan_failed)" "$(i18n scan_failed_body)"; return; }
    IFS="$tab" read -r kind total clear ambiguous none overrides < "$scan"
    list="$(mktemp "$RUNNER_STAGING_ROOT/gameid-review.XXXXXX")" || { rm -f "$scan"; return; }
    tail -n +2 "$scan" > "$list"; rm -f "$scan"
    if [ "$ambiguous" -eq 0 ]; then
        rm -f "$list"; msg "$(i18n global_scan)" "$(i18n gameid_scan_summary "$total" "$clear" "$none" "$overrides")"; return
    fi

    # Keep the scan results for this review session. After a manual association,
    # remove only the processed item and return directly to the remaining list.
    while true; do
        remaining="$(awk -F "$tab" '$1=="ITEM" && $3=="AMBIGUOUS" {n++} END{print n+0}' "$list")"
        if [ "$remaining" -eq 0 ]; then
            rm -f "$list"
            msg "$(i18n global_scan)" "$(i18n gameid_scan_done)"
            return
        fi

        if command -v dialog >/dev/null 2>&1; then
            local opts=() rec ri rs rscore rt rp rb rg label
            while IFS="$tab" read -r rec ri rs rscore rt rp rb rg; do
                [ "$rec" = "ITEM" ] || continue
                [ "$rs" = "AMBIGUOUS" ] || continue
                label="$(i18n ambiguous_label "$rt" "$rb" "$rg" "$rscore")"
                opts+=("$ri" "$label")
            done < "$list"
            choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n global_scan_title)" --menu "$(i18n global_scan_review_prompt "$total" "$clear" "$remaining" "$ambiguous" "$none" "$overrides")" 34 120 20 "${opts[@]}")" || { rm -f "$list"; return; }
        else
            awk -F "$tab" '$1=="ITEM" && $3=="AMBIGUOUS"' "$list"
            printf "\n%s" "$(i18n number_prompt)"; read -r choice
            [ -n "$choice" ] || { rm -f "$list"; return; }
        fi

        selected="$(awk -F "$tab" -v n="$choice" '$1=="ITEM" && $2==n && $3=="AMBIGUOUS" {print; exit}' "$list")"
        [ -n "$selected" ] || continue
        IFS="$tab" read -r kind idx status score title path best gid <<< "$selected"

        associate_game "$title" "$path"

        # Only remove the item when an override for this exact game path now exists.
        # This also handles a cancelled candidate/store dialog safely: the item stays.
        if python3 "$helper" list 2>/dev/null | awk -F "$tab" -v p="$path" '$5==p {found=1} END{exit(found?0:1)}'; then
            tmp_review="$(mktemp "$RUNNER_STAGING_ROOT/gameid-review-next.XXXXXX")" || { rm -f "$list"; return; }
            awk -F "$tab" -v n="$idx" '!( $1=="ITEM" && $2==n )' "$list" > "$tmp_review"
            mv "$tmp_review" "$list"
            overrides=$((overrides + 1))
        fi
    done
}

gameid_override_menu() {
    local helper="$ROOT/umu-gameid-manager.py" action selected idx title path list choice tab
    tab="$(printf '\t')"
    [ -s "$helper" ] || { msg "$(i18n game_compat_title)" "$(i18n gameid_manager_missing "$helper")"; return; }
    while true; do
        action="$(menu_choice "$(i18n game_compat_title)" --description "$(i18n help_gameid)" "1" "$(i18n gameid_menu_scan)" "2" "$(i18n gameid_menu_associate)" "3" "$(i18n gameid_menu_show)" "4" "$(i18n gameid_menu_delete)" "0" "$(i18n back)")" || return
        case "$action" in
          1) global_game_scan ;;
          2)
            [ -s "$WINDOWS_GAMELIST" ] || { msg "$(i18n error)" "$(i18n gamelist_missing "$WINDOWS_GAMELIST")"; continue; }
            list="$(mktemp "$RUNNER_STAGING_ROOT/gameids.XXXXXX")" || continue
            python3 "$helper" games > "$list" || { rm -f "$list"; msg "$(i18n error)" "$(i18n gamelist_read_failed)"; continue; }
            if command -v dialog >/dev/null 2>&1; then
                local opts=() i n gp
                while IFS="$tab" read -r i n gp; do [ -n "$i" ] && [ -n "$n" ] && opts+=("$i" "$n"); done < "$list"
                choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n choose_windows_game)" --menu "$(i18n choose_windows_game_prompt)" 30 100 20 "${opts[@]}")" || { rm -f "$list"; continue; }
            else cat "$list"; printf "\n%s" "$(i18n number_prompt)"; read -r choice; fi
            selected="$(awk -F "$tab" -v n="$choice" '$1==n {print; exit}' "$list")"; rm -f "$list"
            [ -n "$selected" ] || continue
            IFS="$tab" read -r idx title path <<< "$selected"
            associate_game "$title" "$path" ;;
          3)
            list="$(python3 "$helper" list 2>/dev/null)"; [ -n "$list" ] || list="$(i18n manual_none)"; msg "$(i18n manual_associations)" "$list" ;;
          4)
            list="$(python3 "$helper" list 2>/dev/null)"; [ -n "$list" ] || { msg "$(i18n manual_associations)" "$(i18n manual_none)"; continue; }
            if command -v dialog >/dev/null 2>&1; then
                local dopts=() di dt dg ds dp label
                while IFS="$tab" read -r di dt dg ds dp; do [ -n "$di" ] || continue; label="$dt [$dg / $ds]"; dopts+=("$di" "$label"); done <<< "$list"
                choice="$(dialog --stdout --ok-label "$(i18n accept)" --cancel-label "$(i18n cancel)" --title "$(i18n delete_association)" --menu "$(i18n delete_association_prompt)" 28 105 18 "${dopts[@]}")" || continue
            else printf "%s\n" "$list"; printf "\n%s" "$(i18n number_prompt)"; read -r choice; fi
            if python3 "$helper" delete --index "$choice"; then log "gameid_override=deleted index=$choice"; msg "$(i18n association_deleted)" "$(i18n association_deleted_body)"; else msg "$(i18n error)" "$(i18n delete_impossible)"; fi ;;
          0|"") return ;;
        esac
    done
}

maintenance_menu() {
    while true; do
        local choice
        choice="$(menu_choice "$(i18n maintenance_title)" --description "$(i18n help_maintenance)" \
            "1" "$(i18n diagnostic_full)" \
            "2" "$(i18n repair_integration)" \
            "3" "$(i18n clean_runtime)" \
            "4" "$(i18n clean_logs)" \
            "5" "$(i18n clean_ro)" \
            "6" "$(i18n uninstall)" \
            "7" "$(i18n runtime_recovery_title)" \
            "8" "$(i18n prefix_analysis)" \
            "9" "$(i18n runner_links_title)" \
            "0" "$(i18n back)")" || return
        case "$choice" in
            1) verify_install ;;
            2) upgrade_integration ;;
            3) clean_umu_runtime_data ;;
            4) clean_umu_logs ;;
            5) orphan_runner_protections ;;
            6) uninstall_menu ;;
            7) runtime_recovery_menu ;;
            8) scan_prefix_refs ;;
            9) runner_link_diagnostic ;;
            0|"") return ;;
        esac
    done
}

update_toolbox() {
    local startup_confirmed="${1:-0}"
    require_net || return
    local base latest_url tag latest asset checksum download_base tmp pkg root newroot backup ts

    base="https://github.com/$TOOLBOX_REPO"
    latest_url="$(curl -fsSL -o /dev/null -w '%{url_effective}' "$base/releases/latest")" || {
        msg "$(i18n toolbox_update_title)" "$(i18n update_latest_failed)"
        return
    }
    tag="$(basename "$latest_url")"
    case "$tag" in
        v*) latest="${tag#v}" ;;
        *) msg "$(i18n toolbox_update_title)" "$(i18n update_bad_tag "$tag")"; return ;;
    esac

    if [ "$latest" = "$TOOLBOX_VERSION" ]; then
        msg "$(i18n toolbox_update_title)" "$(i18n update_current "$TOOLBOX_VERSION")"
        return
    fi
    if ! version_is_newer "$TOOLBOX_VERSION" "$latest"; then
        msg "$(i18n toolbox_update_title)" "$(i18n update_not_newer "$tag" "$TOOLBOX_VERSION")"
        return
    fi

    asset="UMU-Runner-Toolbox-$tag.zip"
    checksum="$asset.sha256"
    download_base="$base/releases/download/$tag"

    if [ "$startup_confirmed" != "1" ]; then
        if ! yesno "$(i18n toolbox_update_title)" "$(i18n update_confirm "$TOOLBOX_VERSION" "$latest" "$UMU_BACKUP")"; then return; fi
    fi

    tmp="$(mktemp -d "$RUNNER_STAGING_ROOT/toolbox-update.XXXXXX")" || { msg "$(i18n toolbox_update_title)" "$(i18n update_tmp_failed)"; return; }
    if ! curl -fL --retry 3 --connect-timeout 15 -o "$tmp/$asset" "$download_base/$asset"; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_download_failed)"; return; fi
    if ! curl -fL --retry 3 --connect-timeout 15 -o "$tmp/$checksum" "$download_base/$checksum"; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_checksum_missing "$tag")"; return; fi
    if ! (cd "$tmp" && sha256sum -c "$checksum"); then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_checksum_failed)"; return; fi
    if ! unzip -q "$tmp/$asset" -d "$tmp/extracted"; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_extract_failed)"; return; fi

    pkg="$(find "$tmp/extracted" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    root="$pkg/toolbox"
    if [ -z "$pkg" ] || [ ! -s "$root/umu-toolbox.sh" ] || [ ! -s "$root/VERSION" ]; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_structure_invalid)"; return; fi
    if [ "$(tr -d '\r\n[:space:]' < "$root/VERSION")" != "$latest" ]; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_version_mismatch)"; return; fi
    if ! bash -n "$root/umu-toolbox.sh"; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_script_invalid)"; return; fi
    if [ -s "$root/umu-gameid-resolver.py" ] && ! python3 -m py_compile "$root/umu-gameid-resolver.py" 2>/dev/null; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_resolver_invalid)"; return; fi
    if [ -s "$root/umu-gameid-manager.py" ] && ! python3 -m py_compile "$root/umu-gameid-manager.py" 2>/dev/null; then rm -rf "$tmp"; msg "$(i18n toolbox_update_title)" "$(i18n update_manager_invalid)"; return; fi

    newroot="$UMU_DIR/.toolbox-update.$$"; rm -rf "$newroot"
    cp -a "$root" "$newroot" || { rm -rf "$tmp" "$newroot"; msg "$(i18n toolbox_update_title)" "$(i18n update_prepare_failed)"; return; }
    if [ -d "$ROOT/config" ]; then rm -rf "$newroot/config"; cp -a "$ROOT/config" "$newroot/config" || { rm -rf "$tmp" "$newroot"; msg "$(i18n toolbox_update_title)" "$(i18n update_config_failed)"; return; }; fi

    ts="$(date '+%Y%m%d-%H%M%S')"; backup="$UMU_BACKUP/toolbox-v$TOOLBOX_VERSION-$ts"; mkdir -p "$UMU_BACKUP"
    if ! mv "$ROOT" "$backup"; then rm -rf "$tmp" "$newroot"; msg "$(i18n toolbox_update_title)" "$(i18n update_backup_failed)"; return; fi
    if ! mv "$newroot" "$ROOT"; then mv "$backup" "$ROOT" 2>/dev/null || true; rm -rf "$tmp" "$newroot"; msg "$(i18n toolbox_update_title)" "$(i18n update_replace_failed)"; return; fi

    chmod +x "$ROOT/umu-toolbox.sh" 2>/dev/null || true
    if ! SCRAPER_LOG_FILE="$LOG_DIR/scraper-install.log" \
        "$ROOT/helpers/install-scraper-assets.sh" "$ROOT/scraper-assets" \
        "umu-runner-toolbox" "UMU Runner Toolbox.sh" "UMU Runner Toolbox" \
        "Gestion des runners Proton via UMU sous Batocera, runtimes Steam Linux Runtime, compatibilité des jeux et maintenance." \
        "Manage Proton runners through UMU on Batocera, with Steam Linux Runtime support, game compatibility and maintenance tools." \
        "/userdata/system/umu/config/scraper" \
        "/userdata/system/umu/backups/scraper"; then
        log "scraper_assets_sync=failed after Toolbox update"
    fi
    rm -rf "$tmp"
    if command -v dialog >/dev/null 2>&1; then
        dialog --ok-label "$(i18n accept)" --title "$(i18n toolbox_update_title)" --msgbox "$(i18n update_restart_complete "$TOOLBOX_VERSION" "$latest" "$backup")" 18 90
    fi
    exec env UMU_TOOLBOX_POST_UPDATE=1 UMU_TOOLBOX_PREVIOUS_VERSION="$TOOLBOX_VERSION" "$ROOT/umu-toolbox.sh"
}

sync_pad2key_mapping() {
    local src="$ROOT/ports/UMU Runner Toolbox.sh.keys"
    [ -s "$src" ] || return 0
    mkdir -p "$PORTS"
    if [ ! -s "$PORT_KEYS" ] || ! cmp -s "$src" "$PORT_KEYS"; then
        cp -f "$src" "$PORT_KEYS" 2>/dev/null || return 1
        log "pad2key_mapping=synchronized target=$PORT_KEYS"
    fi
    return 0
}

post_update_integration() {
    [ "${UMU_TOOLBOX_POST_UPDATE:-0}" = "1" ] || return 0
    local previous="${UMU_TOOLBOX_PREVIOUS_VERSION:-inconnue}"
    unset UMU_TOOLBOX_POST_UPDATE UMU_TOOLBOX_PREVIOUS_VERSION
    msg "$(i18n toolbox_update_title)" "$(i18n update_done "$previous" "$TOOLBOX_VERSION")"
    upgrade_integration 1
}

language_menu() {
    local choice
    choice="$(menu_choice "$(ui language_title)" --description "$(i18n help_language)" \
        "fr" "Francais" \
        "en" "English" \
        "0" "$(ui back)")" || return
    case "$choice" in
        fr)
            TOOLBOX_LANGUAGE="fr"
            save_language
            load_i18n
            msg "$(ui language_changed)" "$(ui language_changed_text)"
            ;;
        en)
            TOOLBOX_LANGUAGE="en"
            save_language
            load_i18n
            msg "$(ui language_changed)" "$(ui language_changed_text)"
            ;;
        0|"") return ;;
    esac
}

display_mode_menu() {
    local choice mode font prompt
    while true; do
        mode="$(cat "$ROOT/config/display-mode" 2>/dev/null || true)"
        font="$(cat "$ROOT/config/font-size" 2>/dev/null || true)"
        case "$mode" in fullscreen) ;; *) mode=normal ;; esac
        case "$font" in 11|13|16|18|20) ;; *) font=11 ;; esac
        if [ "$TOOLBOX_LANGUAGE" = fr ]; then
            prompt="Fenêtre : $mode | Police : $font. Relancer depuis Ports pour appliquer."
            choice="$(menu_choice "Affichage" --description "$prompt" "w" "Fenêtre : Normal / Plein écran" "f" "Taille de police : 11 / 13 / 16 / 18 / 20" "0" "Retour")" || return
        else
            prompt="Window: $mode | Font: $font. Relaunch from Ports to apply."
            choice="$(menu_choice "Display" --description "$prompt" "w" "Window: Normal / Fullscreen" "f" "Font size: 11 / 13 / 16 / 18 / 20" "0" "Back")" || return
        fi
        case "$choice" in
            w)
                if [ "$TOOLBOX_LANGUAGE" = fr ]; then
                    choice="$(menu_choice "Fenêtre" "normal" "Normal" "fullscreen" "Plein écran" "0" "Retour")" || continue
                else
                    choice="$(menu_choice "Window" "normal" "Normal" "fullscreen" "Fullscreen" "0" "Back")" || continue
                fi
                case "$choice" in normal|fullscreen)
                    mkdir -p "$ROOT/config"
                    printf '%s\n' "$choice" > "$ROOT/config/display-mode" ;;
                esac ;;
            f)
                if [ "$TOOLBOX_LANGUAGE" = fr ]; then
                    choice="$(menu_choice "Police" "11" "11" "13" "13" "16" "16" "18" "18" "20" "20" "0" "Retour")" || continue
                else
                    choice="$(menu_choice "Font" "11" "11" "13" "13" "16" "16" "18" "18" "20" "20" "0" "Back")" || continue
                fi
                case "$choice" in 11|13|16|18|20)
                    mkdir -p "$ROOT/config"
                    printf '%s\n' "$choice" > "$ROOT/config/font-size" ;;
                esac ;;
            0|"") return ;;
        esac
    done
}

sony_controller_info() {
    if [ "$TOOLBOX_LANGUAGE" = fr ]; then
        msg "Manettes Sony / XInput" "Pour les DualShock 4 et DualSense, GE-Proton 11-8 ou supérieur est recommandé via UMU. Depuis 11-8, le repli automatique vers XInput est normalement actif sans réglage manuel. Les jeux disposant déjà d'une configuration explicite dans autorun.cmd conservent leur comportement. Aucun réglage n'est nécessaire dans la Toolbox."
    else
        msg "Sony controllers / XInput" "GE-Proton 11-8 or newer is recommended for DualShock 4 and DualSense with UMU. From 11-8, automatic XInput fallback is normally enabled without manual configuration. Explicit autorun.cmd game settings remain effective. No Toolbox setting is required."
    fi
}

graphics_cache_menu() {
    local choice current title prompt on off back
    current="$(cat "$ROOT/config/graphics-cache-sharing" 2>/dev/null || true)"
    case "$current" in 0) ;; *) current=1 ;; esac
    if [ "$TOOLBOX_LANGUAGE" = fr ]; then
        title="Partage des caches graphiques"
        on="Activer (par défaut)"; off="Désactiver pour comparaison"; back="Retour"
        prompt="État : $current (1=activé, 0=désactivé). Partage des dossiers de cache Batocera avec UMU. Désactiver retrouve le comportement avant le correctif et peut provoquer des recompilations. Aucun cache n'est supprimé. S'applique aux prochains lancements avec l'intégration 3.10.6 ou ultérieure. ENV=UMU_GRAPHICS_CACHE_SHARING=0 ou 1 dans l'autorun est prioritaire pour un jeu."
    else
        title="Graphics cache sharing"
        on="Enable (default)"; off="Disable for comparison"; back="Back"
        prompt="State: $current (1=enabled, 0=disabled). Share Batocera cache directories with UMU. Disabling restores the behavior before the fix and may cause recompilation. No cache files are deleted. Applies to subsequent launches with integration 3.10.6 or later. ENV=UMU_GRAPHICS_CACHE_SHARING=0 or 1 in autorun takes priority for a game."
    fi
    choice="$(menu_choice "$title" --description "$prompt" 1 "$on" 0 "$off" back "$back")" || return
    case "$choice" in
        0|1)
            mkdir -p "$ROOT/config" || return 1
            printf '%s\n' "$choice" > "$ROOT/config/graphics-cache-sharing.tmp" || return 1
            mv -f "$ROOT/config/graphics-cache-sharing.tmp" "$ROOT/config/graphics-cache-sharing" || return 1
            log "graphics_cache_sharing_setting=$choice"
            ;;
    esac
}

save_splash_setting() {
    local tmp
    mkdir -p "$ROOT/config" || return 1
    tmp="$(mktemp "$ROOT/config/.$1.XXXXXX")" || return 1
    if ! printf '%s\n' "$2" >"$tmp" || ! mv -fT "$tmp" "$ROOT/config/$1"; then
        rm -f -- "$tmp"
        return 1
    fi
}

splash_menu() {
    local mode logo title choice path mode_label logo_label saved
    local helper="$OVERLAY/umu-batocera/umu-splash.py"
    title="$(i18n splash_title)"
    while true; do
        mode="$(cat "$ROOT/config/splash-mode" 2>/dev/null || true)"
        case "$mode" in
            always) mode_label="$(i18n splash_always)" ;;
            off) mode_label="$(i18n splash_off)" ;;
            *) mode_label="$(i18n splash_auto)" ;;
        esac
        logo="$(cat "$ROOT/config/splash-logo" 2>/dev/null || true)"
        case "$logo" in
            custom) logo_label="$(i18n splash_custom)" ;;
            launcher) logo_label="UMU Launcher" ;;
            *) logo_label="UMU Runner Toolbox" ;;
        esac
        saved="$(awk -F'=[ ]*| ' '/^runtime_space_cache_excluded_kib=[0-9]+ / {v=$2}
            END {if (v != "") printf "%.1f", v/1024}' "$RUNNER_LOG_DIR"/runner-*.log 2>/dev/null || true)"
        choice="$(menu_choice "$title" --description "$(i18n splash_description "$mode_label" "$logo_label" "${saved:--}")" \
            auto "$(i18n splash_auto)" always "$(i18n splash_always)" off "$(i18n splash_off)" \
            toolbox "$(i18n splash_default)" launcher "$(i18n splash_launcher)" \
            custom "$(i18n splash_import)" preview "$(i18n splash_preview)" 0 "$(i18n back)")" || return
        case "$choice" in
            auto|always|off) save_splash_setting splash-mode "$choice" || msg "$title" "$(i18n splash_write_error)" ;;
            toolbox|launcher) save_splash_setting splash-logo "$choice" || msg "$title" "$(i18n splash_write_error)" ;;
            custom)
                if command -v dialog >/dev/null 2>&1; then
                    path="$(dialog --stdout --title "$(i18n splash_pick)" --fselect /userdata/ 20 86)" || continue
                else
                    path="$(input_box "$title" "$(i18n splash_pick)" "/userdata/")" || continue
                fi
                [ -n "$path" ] || continue
                if python3 -I "$helper" import "$path" >>"$LOG" 2>&1; then
                    save_splash_setting splash-logo custom || msg "$title" "$(i18n splash_write_error)"
                else
                    msg "$title" "$(i18n splash_invalid)"
                fi ;;
            preview) python3 -I "$helper" preview >>"$LOG" 2>&1 || msg "$title" "$(i18n splash_unavailable)" ;;
            0|"") return ;;
        esac
    done
}

settings_menu() {
    local choice
    while true; do
        if [ "$TOOLBOX_LANGUAGE" = fr ]; then
            choice="$(menu_choice "Paramètres" --description "Langue, affichage et comparaison des caches graphiques." "l" "Langue" "d" "Affichage" "b" "$(i18n splash_title)" "c" "Partage des caches graphiques (test performances)" "s" "Conseil : manettes Sony (GE-Proton 11-8+)" "0" "Retour")" || return
        else
            choice="$(menu_choice "Settings" --description "Language, display and graphics cache comparison." "l" "Language" "d" "Display" "b" "$(i18n splash_title)" "c" "Graphics cache sharing (performance test)" "s" "Sony controller advice (GE-Proton 11-8+)" "0" "Back")" || return
        fi
        case "$choice" in
            l) language_menu ;;
            d) display_mode_menu ;;
            b) splash_menu ;;
            c) graphics_cache_menu ;;
            s) sony_controller_info ;;
            0|"") return ;;
        esac
    done
}

latest_stable_toolbox_version() {
    local latest_url tag
    latest_url="$(curl -fsSL --connect-timeout 5 --max-time 10 -o /dev/null -w '%{url_effective}' "https://github.com/$TOOLBOX_REPO/releases/latest" 2>/dev/null)" || return 1
    tag="$(basename "$latest_url")"
    case "$tag" in v*) printf '%s' "${tag#v}" ;; *) return 1 ;; esac
}

version_is_newer() {
    python3 - "$1" "$2" <<'PYVER'
import re
import sys
def v(s):
    match = re.fullmatch(r'(\d+(?:\.\d+){2})(?:-test(\d+))?', s)
    if not match:
        return ()
    # A stable release supersedes its own test builds.
    return tuple(map(int, match[1].split('.'))) + (match[2] is None, int(match[2] or 0))
cur, new = v(sys.argv[1]), v(sys.argv[2])
sys.exit(0 if cur and new and new > cur else 1)
PYVER
}

startup_update_check() {
    [ "${UMU_TOOLBOX_SKIP_UPDATE_CHECK:-0}" = "1" ] && return 0
    local latest=""
    latest="$(latest_stable_toolbox_version)" || {
        log "startup_update_check=offline_or_unavailable"
        return 0
    }
    [ -n "$latest" ] || return 0
    if ! version_is_newer "$TOOLBOX_VERSION" "$latest"; then
        log "startup_update_check=no_update installed=$TOOLBOX_VERSION latest=$latest"
        return 0
    fi
    log "startup_update_check=available installed=$TOOLBOX_VERSION latest=$latest"
    if yesno "$(ui update_available)" "$(ui installed_version) : $TOOLBOX_VERSION\n$(ui new_version) : $latest\n\n$(ui update_question)"; then
        update_toolbox 1
    fi
}

documentation_chapter() {
    local guide="$1" chapter="$2" title="$3" tmp
    tmp="$(mktemp)" || return 1
    # Only the selected chapter is displayed; guide contents are never executed.
    if ! awk -v chapter="$chapter" '
        /^@@/ { split(substr($0, 3), header, "|"); active=(header[1] == chapter); next }
        active { print }
    ' "$guide" > "$tmp"; then
        rm -f -- "$tmp"
        return 1
    fi
    if command -v dialog >/dev/null 2>&1; then
        dialog --exit-label "$(i18n back)" --title "$title" --scrollbar --textbox "$tmp" 26 96
    elif command -v less >/dev/null 2>&1; then
        less -- "$tmp"
    else
        cat -- "$tmp"
        pause
    fi
    rm -f -- "$tmp"
}

documentation_about() {
    local guide="$ROOT/docs/guide-$TOOLBOX_LANGUAGE.txt" line chapter title choice
    local -a chapters=()
    if [ ! -r "$guide" ]; then
        msg "$(i18n documentation_title)" "$(i18n documentation_missing)"
        return
    fi
    while IFS= read -r line; do
        case "$line" in
            @@*'|'*)
                chapter="${line#@@}"; title="${chapter#*|}"; chapter="${chapter%%|*}"
                chapters+=("$chapter" "$title") ;;
        esac
    done < "$guide"
    chapters+=("about" "$(i18n documentation_about)" "0" "$(i18n back)")
    while true; do
        choice="$(menu_choice "$(i18n documentation_title)" --description "$(i18n documentation_intro)" "${chapters[@]}")" || return
        case "$choice" in
            0|"") return ;;
            about) msg "$(i18n documentation_title)" "$(i18n documentation_body "$TOOLBOX_VERSION" "$ROOT" "$LOG_DIR")" ;;
            *)
                # Resolve against known menu entries; never use the choice as a path.
                local i
                for ((i=0; i<${#chapters[@]}-4; i+=2)); do
                    if [ "$choice" = "${chapters[$i]}" ]; then
                        documentation_chapter "$guide" "$choice" "${chapters[$((i+1))]}"
                        break
                    fi
                done ;;
        esac
    done
}

main_menu() {
    while true; do
        local choice
        choice="$(menu_choice "UMU Runner Toolbox v$TOOLBOX_VERSION" --description "$(i18n help_main)" \
            "1" "$(ui install_runner)" \
            "2" "$(ui delete_runner)" \
            "3" "$(ui export_runner)" \
            "4" "$(ui game_compat)" \
            "5" "$(ui maintenance)" \
            "6" "$(ui update_toolbox)" \
            "7" "$(ui documentation)" \
            "8" "$([ "$TOOLBOX_LANGUAGE" = fr ] && printf Paramètres || printf Settings)" \
            "0" "$(ui quit)")" || exit 0
        case "$choice" in
            1) install_runner_menu ;;
            2) delete_installed_runner ;;
            3) export_menu ;;
            4) gameid_override_menu ;;
            5) maintenance_menu ;;
            6) update_toolbox ;;
            7) documentation_about ;;
            8) settings_menu ;;
            0|"") clear; exit 0 ;;
        esac
    done
}
install_runner_cli() {
    local requested="${1:-}" base target
    [ -n "$requested" ] || { echo "Usage: $0 --install-runner <runner>" >&2; return 64; }
    [[ "$requested" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || return 64
    base="${requested%-UMU}"
    target="$CUSTOM_DIR/${base}-UMU"
    if [ -e "$target" ] || [ -L "$target" ]; then
        if [ ! -L "$target" ] && verify_runner_manifest "$target"; then echo "already-installed: ${base}-UMU"; return 0; fi
        echo "existing-runner-invalid: ${base}-UMU" >&2
        return 66
    fi
    case "$base" in
        GE-Proton[0-9]*-[0-9]*) install_ge "$base" 1 ;;
        proton-EM-*) install_em "$base" 1 ;;
        Wine-Vanilla-[0-9]*) install_wine vanilla "${base#Wine-Vanilla-}" "${2:-}" ;;
        Wine-TKG-[0-9]*) install_wine tkg "${base#Wine-TKG-}" "${2:-}" ;;
        *) i18n cli_runner_unsupported "$requested" >&2; echo >&2; return 65 ;;
    esac
}
if [ "${1:-}" = "--list-wine" ]; then
    case "${2:-}" in
        vanilla|tkg) wine_catalog list "$2"; exit $? ;;
        *) echo "Usage: $0 --list-wine vanilla|tkg" >&2; exit 64 ;;
    esac
fi
if [ "${1:-}" = "--install-runner" ]; then
    install_runner_cli "${2:-}" "${3:-}"
    exit $?
fi

mkdir -p /userdata/system/scripts
cp "$ROOT/hooks/runner-guard.sh" /userdata/system/scripts/umu-runner-guard.sh &&
    chmod +x /userdata/system/scripts/umu-runner-guard.sh || log "runner_guard_sync=failed"
sync_pad2key_mapping || log "pad2key_mapping=sync_failed"
if [ "${UMU_TOOLBOX_INSTALL_SYNC:-0}" = "1" ]; then
    unset UMU_TOOLBOX_INSTALL_SYNC
    if [ ! -t 0 ]; then UMU_TOOLBOX_SYNC_QUIET=1; fi
    if [ -n "$(installed_runners)" ]; then
        upgrade_integration 1
    else
        msg "$(i18n first_install_title)" "$(i18n first_install_body)"
    fi
    exit 0
fi
post_update_integration
startup_update_check
runtime_recovery_notice
main_menu

