# UMU Runner Toolbox for Batocera

[Guide utilisateur français](docs/README_FR.md) · [English user guide](docs/GUIDE_EN.md)

New to UMU? Start with the user guide, also available offline in the Toolbox’s **Documentation / About** menu.

**UMU Runner Toolbox** is a community tool for installing, managing, validating, updating and sharing **GE-Proton / GDK-Proton / CachyOS Proton / Proton-EM / DW-Proton / Wine Vanilla / Wine TKG + UMU** runners on Batocera.

**[Stable release v0.14.2](https://github.com/Thomson67/umu-runner-toolbox/releases/tag/v0.14.2)** · Runner integration **3.11.1** · [Installation](#installation)

## Testing Wine Vanilla and TKG

**Branch `test-wine` · Toolbox 0.15.0-test1 · Integration 3.12.0-test1**

Close Windows games and back up your test game's prefix and saves. On Batocera x86-64, run the following as root to install the test branch and Wine Vanilla 11.18.

```bash
curl -fsSL https://raw.githubusercontent.com/Thomson67/umu-runner-toolbox/test-wine/install.sh | UMU_INSTALL_CHANNEL=test-wine bash &&
  /userdata/system/umu/toolbox/umu-toolbox.sh --install-runner Wine-Vanilla-11.18-UMU
```

Select **Wine-Vanilla-11.18-UMU** in the game's advanced options in EmulationStation. Check launch, save, exit with Hotkey + Start and relaunch. Check the newest log in `/userdata/system/logs/umu-runner/` for `[umu-wine]` and the graphics versions. A game can still require different versions, Vulkan features or driver support.

To install another version, open **Ports → UMU Runner Toolbox → Install a UMU runner** and choose **Wine Vanilla** or **Wine TKG**. To browse both catalogs over SSH, run these commands.

```bash
cd /userdata/system/umu/toolbox
./umu-toolbox.sh --list-wine vanilla
./umu-toolbox.sh --list-wine tkg
```

The third column gives the exact name for `--install-runner`. The catalog reads all pages of [Kron4ek releases](https://github.com/Kron4ek/Wine-Builds/releases) and caches them for one hour. When both builds are available, the default uses WoW64. To install the classic build alongside it, choose e.g. `Wine-Vanilla-11.18-amd64-UMU`. Classic builds can require 32-bit Linux libraries. The TKG family includes archives named `staging-tkg`. Standalone Staging releases are excluded. When no upstream SHA-256 is available for a Wine archive, the menu asks for separate consent. The CLI refuses these archives unless you explicitly add `--allow-legacy`. Size and structure checks alone cannot verify the archive contents.

Each Wine runner uses umu-launcher 1.4.0 or later and Steam Runtime 4, with its own Wine, [DXVK](https://github.com/doitsujin/dxvk) and [VKD3D-Proton](https://github.com/HansKristian-Work/vkd3d-proton) files. The Toolbox retains its prefix management, save handling, logs and exit synchronization. ProtonFixes and Proton-specific settings are unavailable in these two families.

| Wine version | DXVK at installation | VKD3D-Proton at launch |
|---|---|---|
| 10.1 or later | Latest stable | Enabled |
| 8.0 through 10.0 | 2.6.2 | Enabled |
| 7.1 through 7.x | 2.3.1 | Enabled |
| Earlier than 7.1 | 1.10.3 | Disabled |

The Wine launcher temporarily links graphics DLLs into the prefix and restores previous files after Wine exits. Existing DLL override choices take precedence. To test without the Toolbox graphics layer, add `UMU_WINE_GRAPHICS=0` to the game's existing `ENV=` line in `autorun.cmd`. Remove that flag to restore the usual behavior. A missing Wine integrity reference requires reinstalling the runner. Validation cannot recreate it from unverified files.

## Changes in v0.14.2

**Switching runners.** The launcher can start games such as Street Fighter 6 when a Wine prefix or archive still points to an older runner. It checks each module against the selected runner, including 32-bit print components under `System32/spool`, .NET, graphics and ICU libraries. It also handles relative links, alternative fonts and optional debug files. Invalid replacements and real architecture mismatches still stop preparation.

**Preserving your prefix.** Modules missing from the selected runner can be set aside temporarily after verification. The launcher restores unchanged links, keeps local edits and records temporary changes for recovery after interrupted maintenance or direct launches. Games with identical names use separate working directories when their paths are available. Standalone executables get separate prefixes per runner. Each runner can import a verified legacy prefix once. Internal saves then evolve independently and external save links remain shared.

**Checking a game before launch.** Open **Maintenance → Diagnose runner switching** to compare installed runner templates or check a `.wine` prefix or `.wsquashfs` archive. The diagnostic can simulate removing the original runner and examines standard per-runner bottles in private, read-only views. It writes the report to `/userdata/system/logs/umu-toolbox/runner-links.log`.

Close Windows games before updating. You can keep your existing runners, archives, bottles and `autorun.cmd` files.

## Changes in v0.14.1

Artitux and LinUwUx now recognize the official Batocera 44 Xorg image (`x86_64`, 2026/11/16 12:25, Linux 7.2.8). Update the Toolbox and keep your current runner, game archive and `autorun.cmd`. The two existing v44 modules match all required symbol versions in the official kernel. Game launch and KVM restoration on this image still need hardware testing.

## Changes in v0.14.0

[Guide français](docs/README_FR.md#loading) · [English guide](docs/GUIDE_EN.md#loading)

Add `UMU_DIRECT_SAVE=1` to the game's single `ENV=` line and specify one existing `SAVEDIR=`. The game writes directly to the save folder, including AppData. The launcher takes an exclusive lock in that folder before copying the rest of the prefix. On shared storage, enable this on every client and verify that NFS forwards locks. See the [French setup guide](docs/README_FR.md#directsave) or [English setup guide](docs/GUIDE_EN.md#directsave).

For split Wine prefixes, the new optional `CACHEDIR=` line in `autorun.cmd` keeps selected existing cache directories in place. The game writes directly to the original directories. Both copy directions exclude these paths. All cache mounts live in a private mount namespace. If preflight cannot establish isolation, the full prefix is copied. A later bind failure stops launch. Resuming an interrupted runtime requires the same cache selection.

Use **Settings → UMU loading screen** to preview or disable the optional progress display, choose a logo and see the estimated space saved. Automatic mode opens after two seconds. The helper uses Pygame and accepts PNG artwork. No game-specific menu, marker files or background processes are required.

For local verification, run `python3 -m unittest discover -s tests -v`. On Linux with user namespaces and OverlayFS, `bash tests/check-cache-mounts.sh` exercises real directory mounts, competing launches, immediate save writes, SIGKILL recovery, direct mode and a merged overlay with a simulated game.

## Changes in v0.13.22

- **Switching runners.** The Toolbox checks the prefix used at launch and leaves other runners’ bottles alone. For recognized Wine module links, it looks for the matching module and CPU architecture in the selected runner, even if the previous runner is still installed.
- **Media playback components.** When the selected runner has retired `winegstreamer.dll`, the Toolbox checks its default prefix and the architecture of `winedmo.dll` before removing obsolete system links. Other unresolved modules still stop the launch before repairs begin.
- **Prefix diagnostics.** In **Maintenance and diagnostics**, choose **Check Windows links in a prefix** to count absolute and relative references by runner and see how many targets are missing. This read-only check works on a `.wine` directory or an already mounted prefix.
- **Batocera 43.1 Xorg.** Sonic Racing: CrossWorlds launched from a `.wsquashfs` archive with GE-Proton11-16-UMU on the verified Xorg build. See [supported builds and test results](toolbox/artitux/README.md).

## Artitux and LinUwUx

For a `.wine` or `.wsquashfs` game, place its compatible library next to the executable and add the matching variable to the existing `ENV=` line in `autorun.cmd`.

| Library supplied with the game | Per-game setting |
| --- | --- |
| `Artitux.so` | `UMU_ARTITUX=1` |
| `LinUwUx.so` | `UMU_LINUWUX=1` |

The game uses the UMU runner selected in EmulationStation. `SAVEDIR` is optional. For an Artitux game that needs VBS 2.0, add `ARTITUX_VBS20=1` on the same line.

**Hardware and risks.** The modules require an AMD CPU with SVM enabled and x86-64-v3 support. On the supported Xorg images, the Toolbox also verifies the SHA-256 hash of `/boot/boot/linux` and checks CPU support through glibc. A failed check stops the session before the modules load. Hardware tests have confirmed game launches on Batocera 44 x86-64-v3 and 43.1 Xorg. The 44 Xorg and 43.1 x86-64-v3 images still need hardware tests.

Only an opted-in session loads the external kernel modules. The supervisor temporarily releases AMD KVM and runs the game as `nobody`. Close running virtual machines first. Kernel modules execute with kernel privileges. A fault can freeze Batocera or interrupt pending writes. If module removal or KVM restoration fails, restart Batocera. Use game libraries from a trusted source.

[Supported builds and per-game test results](toolbox/artitux/README.md)

## Per-game Linux CPU affinity

Add `UMU_CPU_AFFINITY=0-14` to the single `ENV=` line in a game’s `autorun.cmd`.
Integration 3.10.18 applies the CPU list before starting UMU and Proton. Use
comma-separated logical CPU IDs or inclusive ranges such as `0-3,8`. The
wrapper keeps only CPUs already allowed by the launcher. An invalid setting or
an empty intersection produces a warning and the launch continues with its
inherited affinity. The UMU runner log records the requested and effective CPU
lists. The setting follows the game when its `autorun.cmd` is packed into a
`.wsquashfs` and requires this integration on the receiving machine.

Sur Batocera, ajoutez `UMU_CPU_AFFINITY=0-14` à la ligne `ENV=` existante ou
créez `ENV=UMU_CPU_AFFINITY=0-14`. Ce réglage s’applique au lancement du jeu
avec un runner UMU compatible et reste dans l’archive `.wsquashfs`.

[Guide français](docs/README_FR.md#affinité-cpu-par-jeu) · [English guide](docs/GUIDE_EN.md#per-game-cpu-affinity)

## Stale compatdata adapter recovery (0.13.15)

All materialized-prefix games now recover abandoned `compatdata/<adapter>/pfx`
bind mounts before checking runtime reuse. This is independent of the game,
archive name and ReShade configuration. The existing session-wide inherited
lock remains held. Recovery requires a valid runtime journal, a dead owner,
and an exact same-inode bind in this mount namespace under UMU compatdata.
Every matching mount is checked before any unmount. Foreign/private namespace
references, nested or stacked mounts, redirected paths and busy mounts stop
recovery with the actual mount target in the runner log. Only normal unmount
is attempted; runtime data is preserved and the existing source-generation
checks still decide whether it can be reused.

Normal exit also logs whether the pfx mount was released. An interrupted exit
can therefore be recovered on the next launch without hard-coding a title or
requiring a reboot. This does not automatically dismantle unrelated gameview
or overlay mounts. Automated regression tests model kernel mount tables;
end-to-end verification of 3.10.17 on Batocera remains required.

It is designed to make UMU-based Wine and Proton runners easy to use from Batocera while keeping the existing Batocera Wine environment isolated. Standard Batocera runners, Wine-TKG and Kron4ek runners are not modified.

## Sony controllers: recommended GE-Proton version

For DualShock 4 and DualSense, **GE-Proton 11-8 or newer is recommended**. Starting with GE-Proton 11-8, native automatic PlayStation-to-XInput fallback is normally available without setting `PROTON_SONY_HIDRAW_XINPUT=1` manually. UMU Runner Toolbox does not force these compatibility variables, preserving the runner default and existing per-game `autorun.cmd` overrides. Older runners are still usable, but may require game-specific configuration. The recommendation appears under Settings > Sony controllers and in the GE-Proton installation picker.

## Features

- Install and safely remove GE-Proton-UMU, GDK-Proton-UMU, CachyOS Proton UMU, Proton-EM-UMU, DW-Proton-UMU, Wine Vanilla and Wine TKG runners.
- Install and update `umu-run` with SHA-512 verification.
- Download GE-Proton releases and verify upstream checksums before installation.
- Choose between Weather-OS and LukasPAH in the GDK-Proton installer. Custom builds are installed under distinct names such as `GDK-Proton11-12-Custom-UMU`. The Toolbox verifies GitHub SHA-256 digests when available and supports historical archive names from both sources.
- Install supported CachyOS Proton Steam Linux Runtime (SLR) releases through the same managed UMU workflow.
- Install official Proton-EM releases from BananaWorks07/Proton with mandatory upstream SHA-256 verification. Releases without an upstream checksum remain visible but are explicitly marked non-installable.
- Install DW-Proton x86_64 releases from dawn-winery/dwproton-mirror with mandatory upstream SHA-512 verification.
- Validate managed runners with integrity manifests.
- Automatically protect all `*-UMU` runners as read-only while an UMU game is running.
- Export a runner or build a self-contained package for sharing.
- Run UMU diagnostics and safely clean UMU runtime data, including materialized prefixes and game views.
- Automatically resolve `GAMEID` and `STORE` from the Batocera Windows gamelist for ProtonFixes. 
- Game Compatibility menu with assisted matching, global ambiguity scan and persistent manual associations.
- Update the Toolbox directly from GitHub Releases with SHA-256 verification and automatic backup.
- Native Batocera Pad2Key support, so the Toolbox can be controlled directly from Ports.
- Preserve native Sony HIDRAW input, PlayStation detection and supported DualSense features; respect explicit compatibility options and Proton game presets.
- Batocera 41 compatibility workarounds for the missing Python `_lzma` module and the `ldconfig` cache required by Steam Runtime / pressure-vessel.

> **v0.13.2:** adds short explanations throughout the menus and introduces runner families for beginners. GAMEID scans load their sources once, and assisted matching prioritizes the main title over edition labels and distinguishes sequel numbers. A user-reported test on 1,265 games took about 50 seconds, down from over two minutes; timings depend on hardware and the available candidate sources.

## How GAMEID and STORE work

For Proton runners, UMU can expose game-specific information to ProtonFixes through the `GAMEID` and `STORE` environment variables. The Toolbox integration resolves these values automatically for Batocera Windows games.

The resolver:

1. Finds the launched game in `/userdata/roms/windows/gamelist.xml`.
2. Uses the Batocera game title to search the bundled UMU database.
3. Resolves the corresponding UMU game ID and store.
4. When a title exists for several stores, checks the available ProtonFixes gamefixes to select the appropriate store when possible.
5. Falls back to `GAMEID=umu-default` when no reliable match is found.

This allows ProtonFixes to load game-specific fixes when available without requiring users to manually maintain `GAMEID` or `STORE` values.

`.pc`, `.wine` and `.wsquashfs` containers are supported by the resolver when matching Batocera games and applying GAMEID/STORE information.

For `.wsquashfs` games, integration v3.9.3 keeps the game payload on Batocera's merged OverlayFS view but materializes the Proton/Wine PFX on a real filesystem under `/userdata/system/umu/materialized-prefixes`. The external game view is exposed under `/userdata/system/umu/gameviews`. Compressed-game compatdata identities are runner-specific to prevent unwanted cross-migrations between managed runners.

Integration 3.10.9 excludes the old game directory retained by an active Ultimate Wine Toolbox update from `.wine` prefix materialization. It verifies the active UWT state and update journal against the exact prefix and backup path, then preserves that backup during return persistence as well. Unrelated `.bak` directories and launches without a matching update journal keep their existing behavior. Install integration updates only after the current UMU session has ended; it does not change a running wrapper.

Integration **3.10.10** also repairs stale links to a removed runner using the explicitly selected runner. Wine PE modules, including DLLs, executables, drivers and themes, require the same filename and matching PE architecture. Replacements become private prefix files; runners remain protected. Missing font links under Windows/Fonts are replaced from the selected runner when available, or removed when already dangling so Wine can use its font fallbacks. Other unresolved entries are all reported before changing prefix files. The pre-launch guard uses Batocera's per-game runner selection as well.

Integration **3.10.9** automatically removes materialized prefixes after prefix changes are successfully synchronized and runtime mounts are released. `.wine` changes return to the original prefix; compressed-game changes return to Batocera's writable merged bottle, leaving the archive and external game directory untouched. Saves handled by direct mode must also synchronize successfully before removal. The copy preflight excludes the game and validated UWT backup, checks available space and reserves 256 MiB.

Sessions share a runtime lock with manual cleanup. A journal tracks the process identity (including boot and start time), preparation and synchronization. Interrupted preparation copies can be reclaimed automatically at the next launch. Unsynchronized game sessions remain available for recovery. At the next launch, a complete owned copy with the same verified source generation, runner identity, direct-mode setting and game directory is reused without another copy, including after Hotkey + Start. If the identity cannot be verified, reuse and overwrite are refused. Old copies without a journal are retained once under `.legacy-*` on first reuse; they require review rather than automatic deletion. The Toolbox offers **Maintenance > Retained UMU copies**, with game, occupied space, last recorded state, runner and launch log when available. It explains how to resume a verified copy through the same game in EmulationStation, or allows discarding one copy after confirmation. Copies with missing or invalid regular journals can be explicitly discarded after confirmation and fresh activity/mount checks; redirected journals remain refused. Bulk runtime cleanup refuses to proceed while recovery copies remain. A changed copy invalidates an earlier discard selection. New synchronization failures retain their cause in the journal and request an ES notification; abrupt interruptions are reported when the Toolbox next opens. Automatic cleanup only removes owned, disposable copies and refuses active mounts, including mounts in surviving containers. Compatdata, shader caches, runners and persistent saves are not automatically purged.

## Working-copy recovery

Integration **3.10.16**, Toolbox **0.13.14**, verifies the real loop-backed archive generation (backing path, inode, size and nanosecond timestamps), prefix registries/autorun, selected runner and direct mode before reusing an interrupted session. Replacing an archive at the same path, rolling back a game, or lacking trustworthy generation information starts a fresh prefix and retains the previous copy separately for inspection. No full archive hashing is required. Unverifiable archive layouts disable automatic recovery reuse.

Hotkey + Start may kill the wrapper and all its children without running EXIT cleanup. Such a session is retained. For `UMU_DIRECT_GAME=1`, the save path and original external target are journaled before the link is replaced. The next verified launch resumes the game-side real save directory without recopying older external saves. A source changed during that interruption, missing/unknown save history, or partial save-return transaction refuses automatic save recovery and preserves the files for manual review. Successful prefix and direct-save synchronization, followed by released mounts, removes the materialized prefix. One `.umu-direct-previous` save generation is still retained separately; it is not a materialized prefix.

Maintenance can explicitly discard a local prefix without a journal. Selection fingerprints cover nested file metadata and journal contents; a changed selection, active session, mounted subtree or redirected journal refuses deletion. The menu displays the actual discard error. Discarding a prefix does not delete direct-mode save leftovers in the game directory.

Local regression tests kill an entire shell process group with SIGKILL and exercise normal exits, interrupted direct saves, late interruption between prefix and save return, changed sources and synchronization failures. These tests model compressed overlays and mount namespaces.

## Automatic Steam ProtonFix fallback

When a title is absent from the UMU database, the resolver can inspect the locally installed `gamefixes-steam/*.py` ProtonFixes. It reads only the module docstring, never executes the fix during detection, and accepts an automatic Steam AppID only when exactly one ProtonFix title matches the normalized Batocera title. Ambiguous or missing matches remain on the safe fallback. Successful detections are logged as `AUTO_STEAM_MATCH`.

## Manual GAMEID / STORE overrides

The main menu now includes **Game Compatibility**. It can scan the Windows gamelist for ambiguous matches, propose ranked candidates from the bundled UMU database and installed Steam ProtonFixes, then offer the stores linked to the selected candidate. Manual associations take priority over automatic detection and can be removed at any time to return to automatic resolution. They are stored in `config/gameid-overrides.csv` and preserved across Toolbox updates.

The compatibility UI considers `.wsquashfs`, `.wine`, `.pc` and `.wtgz` game entries. Raw `.exe` entries are ignored to avoid indexing technical Wine executables. Global scans count unmatched games in the summary but only present ambiguous matches for review; after saving an association, the same scan result remains open so several ambiguous games can be processed in sequence.

The scan reads game entries from `gamelist.xml`; it does not recursively explore the contents of `.wine` prefixes or media directories. The candidate database and installed Steam ProtonFix titles are loaded once per scan.

Assisted matching gives priority to the main title. Labels such as “Definitive Edition”, “Deluxe” or “Remastered” help distinguish related variants but cannot make an unrelated game a probable match on their own. Different sequel numbers are penalized, and trailing Roman and Arabic sequel numbers are treated consistently. Subtitles remain part of the title. When the exact edition is unavailable, a suggestion for the base game still requires manual review.

These ranking changes concern the compatibility menu's suggestions; they do not make new automatic GAMEID assignments during a scan.

The maintenance menu can also clean UMU Runner and Toolbox logs while preserving the current Toolbox session log.

## Runner integrity and protection

Managed GE-Proton-UMU, GDK-Proton-UMU, CachyOS Proton UMU, Proton-EM-UMU, DW-Proton-UMU, Wine Vanilla and Wine TKG runners receive an integrity manifest when they are prepared by the Toolbox.

Before sensitive maintenance, migration or export operations, the Toolbox can verify that manifest. A runner whose managed files no longer match its reference manifest is treated as modified rather than silently trusted.

During an UMU game launch, all managed `*-UMU` runners are protected as read-only. The game's Wine prefix remains writable. This prevents a prefix reused with several Wine or Proton versions from accidentally altering another runner.

## Installation

For Wine Vanilla and TKG, use the [test branch instructions](#testing-wine-vanilla-and-tkg) above. This command installs the latest stable release.

Close all UMU games, then run this command as `root` on Batocera. The installer backs up the previous Toolbox, keeps its configuration and updates eligible managed runners.

```bash
curl -fsSL https://raw.githubusercontent.com/Thomson67/umu-runner-toolbox/main/install.sh | bash
```

The bootstrap installer detects the latest stable GitHub release, downloads the release package and SHA-256 checksum, verifies it, then runs the packaged installer locally.

After installation, the Toolbox is available from:

```text
Ports -> UMU Runner Toolbox
```

Toolbox files are installed under:

```text
/userdata/system/umu/toolbox
```

Exports are stored under:

```text
/userdata/system/umu/exports
```

## Local installation

Download a release archive, extract it, then run as `root`:

```bash
chmod +x install.sh
./install.sh
```

## Installing a UMU runner

Open **UMU Runner Toolbox** from Batocera Ports and select **Install a UMU runner**. Choose a family and release. Wine Vanilla and TKG require the [test branch](#testing-wine-vanilla-and-tkg).

The Toolbox downloads the selected Wine or Proton release, verifies the available upstream checksum/digest, adds the Batocera/UMU integration and creates the integrity manifest.

The resulting runner can then be selected from the advanced options of a Windows game in EmulationStation.

## Updating

The Toolbox can update itself from GitHub Releases. The update package and SHA-256 checksum are downloaded and verified before replacement. The current Toolbox is backed up first, and the local `config/` directory is preserved.

`umu-run` can also be updated independently from the Toolbox, with SHA-512 verification when the upstream checksum is available.

Runner integration upgrades are applied only to managed runners that pass the required integrity checks.

Installing or updating Toolbox v0.12.0 also migrates the integration of existing healthy managed runners to v3.9.3. Modified runners that fail their integrity manifest are left untouched. If a live UMU/Wine process is detected, migration is safely deferred; Maintenance can also identify and remove orphaned read-only runner protections left after a forced termination.

## Compatibility

The project supports Batocera Windows game formats including:

- `.pc`
- `.wine`
- `.wsquashfs`
- Wine bottles

Batocera 41 requires additional compatibility handling for Steam Runtime / pressure-vessel. The Toolbox provides the required workaround while preserving the native UMU path on Batocera versions that already provide the necessary host components.

Earlier compatibility work was successfully tested on Batocera 41 with:

- `GE-Proton10-25-UMU`
- `GE-Proton11-5-UMU`

Compatibility can still vary depending on the game, Wine or Proton version, GPU driver and Batocera version.

### DualShock / DualSense

Some games using Sony controllers may require HIDRAW. If a DualShock or DualSense controller is not detected correctly, enable HIDRAW in the game's advanced settings and try again. Do not enable it systematically when the game already works correctly.

The integration no longer forces `PROTON_SONY_HIDRAW_XINPUT=1` when HIDRAW is enabled. Leave this option unset for native Sony support. Use `ENV=PROTON_SONY_HIDRAW_XINPUT=1` in the game autorun only when XInput compatibility is needed, or `0` for an explicit native-mode test. Proton may still apply its own per-game presets.

## Diagnostics and logs

The **Maintenance and diagnostics** menu provides runner integrity checks, protection status, integration repair/upgrade tools and a complete UMU diagnostic.

Logs are stored in:

```text
Runner wrapper: /userdata/system/logs/umu-runner/
Toolbox:        /userdata/system/logs/umu-toolbox/
```

UMU runtime data can also be cleaned from the Toolbox when no UMU launch is active. Optional Mesa/RADV graphics caches are handled separately. This cleanup does not remove `umu-run`, Steam Runtime UMU, ProtonFixes, runners, Batocera game data or UMU saves.

## Exporting and sharing runners

The Toolbox supports two export modes:

**Self-contained/shareable package**  
Recommended when the destination Batocera system does not yet have the UMU infrastructure. The package contains the runner, its integrity information, an installer and checksum controls.

**Runner-only archive**  
Useful for backup or transfer to a Batocera installation that is already prepared for UMU.

Modified runners that fail integrity verification are not trusted for normal managed export.

## Uninstallation

To remove the Toolbox itself, run the provided `uninstall.sh` script as `root`.

The uninstaller removes the Toolbox directory, its Ports launcher and a legacy pre-v0.5.2b Toolbox directory if it still exists. It intentionally keeps installed managed UMU runners, UMU, games, Wine bottles and saves.

## Documentation

The detailed installation and sharing guide is available in [docs/GUIDE_PARTAGE_ET_INSTALLATION.txt](docs/GUIDE_PARTAGE_ET_INSTALLATION.txt).

## Credits

UMU Runner Toolbox is a community project built to integrate the UMU ecosystem and GE-Proton, GDK-Proton, CachyOS Proton, Proton-EM, DW-Proton, Wine Vanilla and Wine TKG runners with Batocera.

It relies on and is intended to work alongside the upstream projects that make this possible, including **UMU Launcher**, **GE-Proton**, **GDK-Proton**, **CachyOS Proton**, **Proton-EM**, **DW-Proton**, **WineHQ**, **Kron4ek Wine-Builds**, **DXVK**, **VKD3D-Proton**, **ProtonFixes**, **Steam Runtime** and **Batocera**. All trademarks and project names belong to their respective owners.

## License

This project is distributed under the **GNU General Public License v3.0 (GPL-3.0)**. See [LICENSE](LICENSE).


## Per-game compatibility: direct mode

With `UMU_DIRECT_SAVE` disabled, the following compatibility behavior applies. Add `UMU_DIRECT_GAME=1` to the single `ENV=` line in `autorun.cmd` for games rejecting redirected paths or save symlinks. Other games retain their launch mode. Integration 3.10.5 preserves Steam Runtime and runner protection. `SAVEDIR` saves inside the game directory are copied into a real directory at launch, synchronized on exit, then the Batocera link is restored. One recovery snapshot is retained inside the game's save directory as `.umu-direct-previous` and excluded from subsequent copies. Close the game normally; forced termination may require recovery. Copies need free space and time proportional to save size.

### Stable game paths on C:

Integration 3.10.7 exposes the original top-level game directory inside Proton's active `pfx/drive_c` with a temporary directory bind. A source `drive_c/game` is thus available as `C:\game`, including files selected by launchers, without copying game data into the materialized prefix. A different original folder name is preserved. This applies to split `.wine` and merged `.wsquashfs` launches; `.pc` and standalone prefix layouts are unchanged.

Normal launches also use this view for the executable and working directory. `UMU_DIRECT_GAME=1` keeps its existing launch paths and gains the C: view as an additional access path. Original game files and save redirects remain the source of data. The temporary view is unmounted before `.wine` prefix persistence and before the parent pfx mount; game contents are excluded from prefix copying.

For comparison, `UMU_C_GAME_PATH=0` in the game's `ENV=` line restores the previous path behavior. Existing application settings containing `S:\...` are not rewritten: select the C: path once in the application. The runner log records `runtime_c_game_*`. The FH2 direct-mode test on Batocera validated a race, save and relaunch with progress retained.

### Graphics cache visibility

Configured, existing VKD3D, DXVK, Mesa and NVIDIA cache directories are shared read/write with Steam Runtime. This preserves Batocera cache locations and avoids repeated compilation when an inherited cache path was invisible inside UMU. Cache sharing decisions are recorded in the runner log.

With integration 3.10.6, **Settings → Graphics cache sharing** enables or disables this automatic sharing for performance comparisons. It defaults to enabled and takes effect on the next launch. A game can override the global setting with `UMU_GRAPHICS_CACHE_SHARING=0` (off) or `1` (on) in its autorun `ENV=` line. The runner log records `graphics_cache_sharing=0` or `1`.

Disabling restores the mount behavior before the visibility fix; it does not delete caches or disable every Proton/Mesa cache. Existing user-provided mounts and default runtime shares remain available. Recompilation may return when Batocera's configured cache is no longer visible, so distinguish the first launch from subsequent launches when comparing performance.

Integration **3.10.12** also handles Batocera releasing the original `/run/wine` overlay before prefix persistence. If that path no longer reports OverlayFS, the wrapper may return changes through its own still-mounted alias, but only when it is writable and matches the recorded upperdir and lowerdir. It never writes directly into the SquashFS lowerdir or an unmounted placeholder. Source-generation checkpoints read the same live alias while retaining the original source identity in the journal. Refusals record the observed original/alias filesystem types and the failed check. An older recovery copy may remain separately after this integration upgrade; inspect or discard it through Maintenance after validating the game.

Integration **3.10.13** fixes a false `refused-alias-upperdir` for game paths containing spaces: alias OPTIONS are read decoded, without raw-mode hex escaping, matching initial overlay discovery. `--notruncate` preserves the full option values. A regression test uses the real util-linux findmnt formatter with an isolated mountinfo table and the FH2 path; matching upperdir/lowerdir checks remain mandatory.

Integration **3.10.14** mirrors prefix contents in place instead of removing and recreating matching root directories. This avoids the FH2 `dosdevices: Directory not empty` failure while still deleting obsolete entries, preserving the current autorun, excluded game and validated UWT backup. Files are staged on the target filesystem and replaced individually, so target symlinks and runner hardlinks are not followed for writes. Matching directory inodes are retained. A failed or interrupted return still requires recovery; file replacement does not make the entire return transaction atomic. The reserved `.umu-prefix-sync-*` staging directories are not materialized or included in prefix return data; normal completion removes the current staging directory.

Integration **3.10.15** creates each temporary file/link beside its destination instead of moving a shared root-staged entry into merged subdirectories. This adapts the return path after FH2 reported ENOENT while replacing `drive_c/openxr/wineopenxr64.json`. Individual replacements remain private and atomic; common directory roots stay in place. Temporary candidates are excluded from return data at every level and removed on normal return/error. Failure diagnostics include source, target, parent and candidate availability. Regression tests model return failures. End-to-end FH2 validation with integration 3.10.16 confirmed successful synchronization.

Integration **3.10.16** adds a native stop barrier. For an exact original-prefix session match, `bin/wineserver -w` waits for real Wine and then for the verified host launch wrapper to end its return and mount cleanup. Internal Proton waits and runner-only fallback matches do not wait for their parent. The session mapping records the owner's boot/start token; dead, zombie or reused PIDs release the wait. Forced termination does not discard unsynchronized data. Native error codes are preserved.

This addresses a lifecycle race suggested by FH2's missing original mount and ENOENT during prefix return: Batocera's native cleanup removes its OverlayFS workdir after waiting for wineserver, while waiting for Wine alone does not cover the host wrapper's return copy. The wrapper now logs `runtime_workdir` and refuses return with code 14 if its internal `work` directory has already disappeared. Tests model native cleanup after -w and assert that both prefix/direct-save return and owner mount cleanup finish first; the user validated FH2/Azimuth on Batocera with a race, save and relaunch: progress retained and no synchronization warning. `wineserver-stop.log` records `runtime_wait_begin` / `runtime_wait_end`. Old sessions without an owner token retain their previous stop behavior. Install only with games closed.
