# UMU Runner Toolbox — getting started

Install a runner, play and maintain your setup. The same guide is available offline in **Documentation / About** in the Toolbox.

[Guide français](README_FR.md) · [Project / technical details](../README.md)

- [Getting started: install a runner and play](#start)
- [Wine, Proton and UMU: the vocabulary](#basics)
- [Choose from seven runner families](#runners)
- [Try Wine Vanilla and TKG](#wine)
- [A tour of the menus](#menus)
- [Game compatibility: GAMEID and fixes](#compat)
- [Controllers, display and graphics caches](#controllers)
- [Loading screen and per-game caches](#loading)
- [Saves and working copies: what does UMU keep?](#saves)
- [Direct saves and per-folder locking](#directsave)
- [Direct mode: an option for particular games](#direct)
- [Maintenance: check, repair and clean](#maintenance)
- [Updates, export and sharing](#sharing)
- [Troubleshooting and useful logs](#help)

<a id="start"></a>

## Getting started: install a runner and play

YOUR FIRST LAUNCH

The Toolbox prepares Wine and Proton runners for UMU on Batocera. Start
your Windows game from EmulationStation as usual. The Toolbox can be closed.

1. Open Ports > UMU Runner Toolbox.
2. Choose Install a UMU runner, a family and a version. GE-Proton is the general
   starting point offered by the menu.
3. Wait for download and preparation to finish.
4. Open your Windows game's advanced options in EmulationStation and select
   the installed runner, whose name ends in -UMU.
5. Launch the game. First-time preparation can take longer.
6. Save in the game, quit and relaunch to check that progress is retained.

Installing a runner does not assign it to every game. Keep several versions
and choose one for each game. Downloads require Internet access and free space
for the runner, runtime and working data. Close games before maintenance.

To install the Toolbox itself, see the stable installation command in:
https://github.com/Thomson67/umu-runner-toolbox

<a id="basics"></a>

## Wine, Proton and UMU: the vocabulary

WHAT DO THESE WORDS MEAN?

Wine lets Windows programs run on Linux.
Proton combines Wine with gaming components, including graphics translation.
It is not an installation of Windows.
A runner is the Wine/Proton version selected to launch a game.
UMU runs Wine or Proton outside Steam in a dedicated Linux environment.
The Steam Runtime supplies Linux libraries; it is not the Steam client.
You do not need to open Steam to launch your Batocera game through UMU.

A Wine prefix is a game's Windows environment: registry, C: drive, components
and settings. It can also contain saves.
A bottle stores changes, notably for compressed games: the archive stays
compressed while changes are stored separately.
Graphics/shader caches contain prepared rendering data. Keeping them can
reduce repeated compilation on subsequent launches.

UMU Runner Toolbox manages runners and their integration. Ultimate Wine
Toolbox is a separate project for preparing, modifying and compressing games.

<a id="runners"></a>

## Choose from seven runner families

CHOOSING A RUNNER

GE-Proton: the menu's general-purpose starting point, with compatibility
and video playback fixes.

GDK-Proton: a WineGDK-oriented variant for games using Microsoft GDK. It does
not guarantee Microsoft Store, subscription or sign-in service compatibility.

Proton-CachyOS: another family with its own changes and options. The Toolbox
installs supported Steam Linux Runtime builds. Compare it for a particular
game; its name alone does not promise better performance on your machine.

Proton-EM: a variant with its own adaptations, including display-related
features depending on the release. Wayland/HDR also depend on Batocera,
your drivers and display. Selecting a runner does not enable everything.

DW-Proton: a community alternative with its own changes, useful when testing
another combination for a difficult game.

Wine Vanilla and Wine TKG
Kron4ek builds both families. Each has its own graphics DLLs. See
“Try Wine Vanilla and TKG” for an example using Wine 11.18.

A practical approach:
- Keep a runner that already works.
- Test alternatives to address a specific problem.
- Change one setting at a time and record the result.
- Keep the old runner until the new one is validated.

Newer is not always better for every game. Version numbers cannot be compared
directly across families. Changing runners can change a game's prefix:
back up important persistent data first. Switching back does not restore it.

Project sources and release notes:
https://github.com/GloriousEggroll/proton-ge-custom
https://github.com/Weather-OS/GDK-Proton
https://github.com/CachyOS/proton-cachyos
https://github.com/BananaWorks07/Proton
https://github.com/dawn-winery/dwproton-mirror
https://github.com/Kron4ek/Wine-Builds/releases

<a id="wine"></a>

## Try Wine Vanilla and TKG

Wine Vanilla uses WineHQ sources built by Kron4ek. Wine TKG adds patches
from the TKG project. Both families use UMU 1.4.0 or later and Steam
Runtime 4. Each runner is independent of other Proton installations.
ProtonFixes and Proton-specific options do not apply.

These families are available on the test-wine branch from version
0.15.0-test1. Close Windows games and back up your test game's prefix
and saves. To install this test build, run the command below as root on
Batocera x86-64.

```bash
curl -fsSL https://raw.githubusercontent.com/Thomson67/umu-runner-toolbox/test-wine/install.sh | UMU_INSTALL_CHANNEL=test-wine bash
```

Open Ports > UMU Runner Toolbox > Install a UMU runner, choose Wine Vanilla
and select 11.18. In the game's advanced options in EmulationStation,
choose Wine-Vanilla-11.18-UMU. Test launching, saving, exiting with
Hotkey + Start and loading the save after restarting.

You can also browse both catalogs and install 11.18 from a terminal.

```bash
cd /userdata/system/umu/toolbox
./umu-toolbox.sh --list-wine vanilla
./umu-toolbox.sh --list-wine tkg
./umu-toolbox.sh --install-runner Wine-Vanilla-11.18-UMU
```

For other versions use the exact name from the third column.
The catalog checks all pages of Kron4ek releases and caches results for
one hour. When both builds are available, the default is WoW64. Choose
11.18-amd64 to install the classic build alongside 11.18. Classic builds may need 32-bit
Linux libraries. Archives named staging-tkg belong to TKG. Standalone
Staging releases are excluded.

The menu asks for separate consent if the publisher provides no SHA-256
for a Wine archive. The CLI rejects such archives unless you explicitly add
--allow-legacy to the install command. Size and structure checks alone
cannot verify the contents.

The Toolbox selects DXVK according to the Wine version.

- Wine 10.1 and later use the latest stable DXVK at installation time.
- Wine 8.0 through 10.0 use DXVK 2.6.2.
- Wine 7.1 through 7.x use DXVK 2.3.1.
- Earlier Wine versions use DXVK 1.10.3 with VKD3D-Proton disabled.

Each runner has its own graphics files. The launcher temporarily links the
DLLs into the prefix and honors explicit WINEDLLOVERRIDES settings.
It restores previous files after Wine exits. To compare behavior without
the bundled DLLs, add UMU_WINE_GRAPHICS=0 to the game's existing ENV= line
in autorun.cmd. Remove it to use the bundled DLLs again.

Vulkan drivers, installed libraries and game versions affect compatibility.
Check the [umu-wine] lines in the latest log under
/userdata/system/logs/umu-runner/. If a Wine runner loses its integrity
reference, remove and reinstall that runner from the menu.

<a id="menus"></a>

## A tour of the menus

WHAT EACH MENU DOES

Install a UMU runner: choose a family and version. The Toolbox downloads,
checks and prepares it. Versions are installed separately.

Delete a runner: frees its space without deleting games or their saves.
Assign a different runner to games that were using the removed one.

Export / share: creates a runner archive or a package with its environment
and installer. See the Sharing chapter.

Game compatibility: checks or overrides game identification for ProtonFixes.
It is not a database guaranteeing that a game will work.

Maintenance and diagnostics: checks installation, repairs integration,
examines retained copies and cleans working data, logs or orphan protections.

Update Toolbox: looks for a published release, preserves local configuration
and backs up the old Toolbox. It does not replace your games.

Documentation / About: select a chapter and scroll through its text.

Settings: language, font size, Toolbox display mode, graphics cache sharing
and Sony controller advice. Language/font settings affect the Toolbox, not
the games. Some display changes take effect when its terminal next opens.

<a id="compat"></a>

## Game compatibility: GAMEID and fixes

IDENTIFYING THE RIGHT GAME

ProtonFixes can apply game-specific components or settings. UMU uses GAMEID
and sometimes STORE to identify the game and its original store. This does
not download games or give access to a store.

Identification normally happens automatically using the Batocera Windows
gamelist title, the UMU database and, for safe matches, locally installed
Steam fixes. Give the game its proper title in EmulationStation.
Without a safe identification, umu-default still allows a launch attempt.

Use Game compatibility when identification needs checking:
1. Scan for ambiguous matches.
2. Select a game and check title, sequel, edition and store carefully.
3. Save the correct association. It takes priority over automatic detection.
4. Relaunch to test.

Advanced users can enter an umu-* GAMEID or numeric Steam AppID. If you do
not know it, use verified suggestions. A scan alone does not save associations.
View or remove an association to return to automatic identification.

A fix is not a guarantee that the game or online services work. A game that
already works generally does not need a manual association.

Add UMU_LINUWUX=1 to the game’s ENV= line to select LinUwUx.so from the
executable directory. Use UMU_ARTITUX=1 for Artitux. SAVEDIR is optional.
For an Artitux VBS 2.0 game, add ARTITUX_VBS20=1 on the same line.

These modes temporarily release KVM and load two external kernel modules.
Close virtual machines first and use a game library you trust. A faulty
module can freeze Batocera or interrupt writes. Restart Batocera if KVM
restoration fails. The modules require an AMD CPU with x86-64-v3 support
and SVM enabled. The Toolbox recognizes the x86_64 Xorg images dated
2026/11/16 12:25 (44, Linux 7.2.8) and 2026/05/29 04:36 (43.1, Linux 6.18.16).
For both images it also verifies the SHA-256 hash of /boot/boot/linux and
checks CPU support through glibc. Hardware tests succeeded on Batocera 44
x86-64-v3 and 43.1 Xorg. The 44 Xorg and 43.1 x86-64-v3 images still need
hardware tests.



<a id="controllers"></a>

## Controllers, display and graphics caches

CONTROLLERS

Start with the game's normal settings. For a poorly recognized DualShock 4
or DualSense, try HIDRAW in the game's advanced options and relaunch.
Settings > Sony controller advice points to GE-Proton 11-8 or newer.

The Toolbox respects the runner's defaults and explicit autorun variables.
Some games support Sony input; others expect Xbox/XInput. Haptics and button
icons also depend on the game, runner and connection. Do not add Sony
variables systematically to every game.

DISPLAY

Font and fullscreen settings improve Toolbox readability. Game resolution,
fullscreen and performance are configured in the game and Batocera.
Change one setting at a time when investigating a problem.

GRAPHICS CACHES

Sharing makes Batocera's configured cache folders visible inside UMU.
Leave it enabled for normal use. First launches can compile shaders;
later launches can benefit from retained data.
The sharing toggle applies to the next launch and deletes no cache.
It does not disable every Proton or Mesa cache.

Maintenance separately offers optional Mesa/RADV cache deletion. These
caches rebuild, potentially causing preparation delays and temporary stutter.
There is no need to clear them after every game.

<a id="loading"></a>

## Loading screen and per-game caches

In Settings > UMU loading screen choose Automatic (after two seconds), Always or Disabled. The screen closes before Wine starts. The percentage estimates prefix copy progress and may advance in steps. Resuming an interrupted copy skips the display.

Use Preview to try the screen. Choose the Toolbox logo, UMU Launcher or a custom PNG up to 8 MiB and 4096 pixels per side. Updates keep the imported image and settings. If Pygame or a usable display is missing, the game can still launch.

To avoid copying large caches, add a separate line in the game's `autorun.cmd` for a split .wine or .wsquashfs prefix. Match the exact path and case on disk. This example selects two existing directories.

```ini
CACHEDIR=drive_c/users/steamuser/AppData/Local/larp/cache;drive_c/users/steamuser/AppData/Local/Temp
```

Separate directories with semicolons. Spaces and multiple `CACHEDIR` lines are supported. Omit the option for a full copy. A folder created on first launch becomes eligible on the next launch.

Select disposable data only. Game writes and deletions take effect immediately, even during an interrupted session. UMU excludes the selected paths from both outgoing and return copies. Saves and other data follow their usual synchronization rules.

Paths must be under `drive_c/users/<profile>/AppData/Local`, LocalLow or Roaming, or `drive_c/ProgramData/<application>`. Names must end in cache or caches, or be Temp or tmp. Redirects, nested mounts and overlaps with `SAVEDIR` are rejected. Avoid nested selections. If private mounts are unavailable, UMU keeps the full copy. The same applies to Artitux or LinUwUx sessions with a separate private prefix or no write access for the game account.

The menu shows the estimated cache volume excluded from the latest copy. Look for cache_bound, cachedir_ignored and runtime_space_cache_excluded_kib in `runner-*.log`. The estimate describes temporary space saved. The original caches remain in the bottle.

<a id="saves"></a>

## Saves and working copies: what does UMU keep?

WHERE CHANGES GO

Supported Batocera Wine launches include .pc, .wine and .wsquashfs games.
Storage details depend on the game's format and configuration.

For .wine prefixes and compressed games, integration can prepare a working
copy of the Windows environment. The game directory is exposed separately,
so the entire game is not copied every launch.

On exit, prefix changes return to the original .wine or compressed game's
bottle. After all required synchronization and mount cleanup succeed, the
working copy is deleted. Batocera's external saves remain separate data.

WHY IS A COPY RETAINED?

Power loss, forced termination or synchronization failure can leave changes
only in that copy. Retention protects them; it is not just disposable clutter.

In Maintenance > Retained UMU copies, inspect the game, runner, date, size
and log. To resume a recoverable session, relaunch the same game with the
same verified source version and runner. Identity is checked before reuse.

Replacing the WSquashFS, changing runners or reinstalling integration can
leave an older copy separate. Its warning does not prove that the newest
session failed. Check progress and the latest launch log.

Discarding a copy deletes its unreturned changes. Check what you need first.
The menu refuses active or mounted copies. Use diagnostics instead of
manually bypassing a refusal.

Hotkey + Start can interrupt processes before cleanup. Integration coordinates
normal native shutdown, but forced termination can still leave recovery data.
For validation, save, quit normally when possible and check after relaunch.
Working copies do not replace personal backups of games and saves.

<a id="directsave"></a>

## Direct saves and per-folder locking

Close the game and back up your saves before the first test. In the `.wine` or `.wsquashfs` game's `autorun.cmd`, specify the folder the game uses. Example for AppData

```ini
SAVEDIR=drive_c/users/steamuser/AppData/Local/AmericasLauncher/shared-saves
ENV=UMU_DIRECT_SAVE=1
```

Keep one `SAVEDIR=` line and one `ENV=` line. Append `UMU_DIRECT_SAVE=1` to any existing variables with a space. Match the profile name and path case. The directory must exist and be writable at launch. It can be a real directory or a Batocera symlink pointing below `/userdata/saves/windows/`.

Select a subdirectory of the game, Documents, My Documents, Saved Games, AppData (Local, LocalLow or Roaming) or an application's ProgramData folder. Avoid redirected parents and nested mounts. Game writes and deletions take effect immediately. UMU excludes the folder from both copy directions and creates no rollback snapshot.

The rest of the prefix still follows the usual process. `CACHEDIR=` remains independent. If you also enable `UMU_DIRECT_GAME=1`, it controls the game path and direct saves take precedence over the compatibility copy described in the next chapter.

For multiple PCs, enable this option on every machine. Verify that both see the same writable NFS directory with remote locking. UMU does not mount the NAS. A second launch using that directory is refused. The hidden file `.umu-direct-save.lock` stays in place. The lock is released when the processes close. Keep this file. Programs that ignore the lock can still write.

If locking or mounting fails, the game will not start. Check `runner-*.log` for `direct_save_bound=`, `direct_save_busy=1` or `direct_save_refused=`. After a forced stop, restart with the same configuration to recover any interrupted game-side link. Exit normally before removing `UMU_DIRECT_SAVE=1`.

<a id="direct"></a>

## Direct mode: an option for particular games

ENABLE ONLY WHEN NEEDED

Some games dislike redirected launch paths or save symlinks. Direct mode
is a per-game compatibility option, used in our Forza Horizon 2/Azimuth test.

Close the game. In autorun.cmd, add UMU_DIRECT_GAME=1 to the existing ENV=
line. If none exists, create:

ENV=UMU_DIRECT_GAME=1

Keep existing variables on the same ENV= line, separated by spaces. Do not
create competing ENV= lines. Remove only this variable to return to normal.

Direct mode still uses UMU. For supported SAVEDIR locations inside the game
directory, it can temporarily replace the save link with a real directory,
copy changes back on exit and restore the link. This needs time and space.

One previous save generation may remain in .umu-direct-previous under the
external save folder. It is separate from temporary prefix copies.
After interruption, recovery depends on verified source identity and state;
uncertain situations are retained for inspection.

The FH2 test for this integration validated a race, save and relaunch with
progress retained and no synchronization warning. This does not validate
every game or every forced exit.

The integration also exposes the game's original C: directory for supported
formats. Seeing C:\game does not by itself require enabling direct mode.

<a id="maintenance"></a>

## Per-game CPU affinity

Available with UMU integration 3.10.18 and later. The Batocera wrapper
sets Linux CPU affinity just before starting UMU and the selected runner. The launched
processes inherit this mask. It selects which logical CPUs can run the game.

In the game’s `autorun.cmd`, create the following line if `ENV=` is missing.

```ini
ENV=UMU_CPU_AFFINITY=0-14
```

If `ENV=` already exists, append `UMU_CPU_AFFINITY=0-14` with a space. Keep a
single `ENV=` line. The setting takes effect on the next launch.

Logical CPU IDs start at 0. Ranges are inclusive, and commas let you
combine IDs and ranges.

- `0-14` selects CPU IDs 0 through 14, for 15 logical CPUs. This value was
  verified with Bionic Commando Rearmed on a machine with 16 logical CPUs.
- `0-3` selects the first four logical CPUs.
- `0,2,4,6` selects those four CPU IDs.
- `0-3,8-11` selects two ranges, for eight logical CPUs.

The wrapper keeps only CPUs already allowed for the launcher. The
`/userdata/system/logs/umu-runner/runner-*.log` file records
`cpu_affinity_requested` and `cpu_affinity_effective`. If the value is invalid
or none of the requested CPUs are allowed, launch continues with the
inherited affinity and the log shows a warning.

Remove `UMU_CPU_AFFINITY` from `ENV=` to return to the usual behavior. The
setting travels with `autorun.cmd` in a `.wsquashfs` archive. The receiving
machine needs a compatible UMU runner with integration 3.10.18 or later.

## Maintenance: check, repair and clean

WHEN SOMETHING LOOKS WRONG

1. Close UMU games.
2. Run Maintenance > Full UMU diagnostics.
3. For integration problems, use Repair / upgrade UMU integration and read
   the result.
4. Test before deleting data.

CHECK WINDOWS LINKS IN A PREFIX

In Maintenance and diagnostics, select Check Windows links in a prefix.
Enter a .wine directory or an already mounted prefix containing drive_c/windows.
The report counts absolute and relative links by runner and identifies how
many targets are missing. This read-only check leaves .wsquashfs files unmounted.

At launch, the Toolbox checks the selected runner before repairing recognized
module links. It matches 32-bit and 64-bit modules separately. If the check
fails, read the latest log for the game under /userdata/system/logs/umu-runner
before making changes to the prefix.

When switching runners, a Windows link may point to a module the new
runner does not ship. For .wine, .wsquashfs and .wtgz games launched from
a working copy, the Toolbox verifies the omission and skips the link in
that copy. The log shows the count under prefix_omitted_modules. Original
links remain available for the next switch unless the game replaces them.

The checks also cover relative links, graphics modules and aliases
declared by Wine. A broken link can point to the active runner instead
if the private copy is unchanged. The Toolbox preserves custom files.
An invalid or wrong-architecture replacement stops preparation and
the log identifies the affected file.

For maintenance calls such as wineboot and direct prefixes, the Toolbox
records system links before setting them aside. It restores them on exit
without overwriting local changes. After an interruption it first checks
that the previous launcher has stopped.

Games with identical names have distinct working directories when their
paths can be identified. For standalone executables, each runner starts
from a copy of the verified legacy prefix if one exists. The original
is kept. Internal saves then evolve independently. Links to external
save folders remain shared.

DIAGNOSE RUNNER SWITCHING

Close games first. In Maintenance, choose Diagnose runner switching. The
first option compares current runner templates and simulates removing the
original runner without changing any installed files. The second checks a
.wine directory, a mounted prefix or a .wsquashfs archive. For archives it
uses private read-only mounts and includes standard bottles under
/userdata/system/wine-bottles/windows/&lt;runner&gt;/&lt;archive&gt;.wine.

The latest report is in /userdata/system/logs/umu-toolbox/runner-links.log.
BLOCK means a predicted refusal. RISK means a possible refusal after removal.
FOREIGN identifies a binary from another runner. REPLACE and OMIT describe
expected substitutions and omissions. SKIP means the check is incomplete,
for example if an older runner has a different integration. A clean report
only covers the inspected links. This check does not launch a game, inspect
the registry or validate local DLLs.

INTEGRITY AND PROTECTION

Managed runners have a manifest of important files. Diagnostics can detect
missing or changed files. During play, managed runners are protected read-only
so a game's prefix cannot accidentally modify their shared components.
The game's prefix remains writable.

An integrity alert is not proof of malware. It means the runner differs from
the expected state. Integration repair is not a universal file restore:
a modified runner can be skipped and may need reinstalling.

CLEANING UMU DATA

The tool shows categories and size before confirmation. Cleanup can remove
working data such as compatdata, prefix views and disposable copies; the
next launch can require preparation again. It preserves runners, UMU, its
runtime and Batocera game data. Bulk cleanup stops while recovery copies
remain to be reviewed. Optional graphics caches are offered separately.

LOGS

Clearing logs frees diagnostic history. Save logs for an open issue before
removing them. The Toolbox already rotates its logs automatically.

ORPHAN READ-ONLY PROTECTIONS

Removes protections left without an active session after abnormal shutdown.
It is not intended to permanently disable runner protection.

UNINSTALL

The choices differ: Toolbox only, UMU and its runners, or everything.
Read the displayed scope: the latter choices also remove UMU data, exports
and recovery copies. They are broader than deleting a single runner.
Back up needed data before confirming.

<a id="sharing"></a>

## Updates, export and sharing

DISTINCT UPDATE TARGETS

Toolbox: management menus/tools, through the update function.
Integration: scripts connecting runners to Batocera, through repair or
installation-time migration of healthy managed runners.
Runner: install another Proton version separately, then select it for a game.
Updating the Toolbox does not select a different Proton for your games.

UMU and its runtime are separate components prepared as installation needs
require. Initial preparation may download data. Close games before updating:
a running wrapper does not gain new code midway through a session.

RUNNER-ONLY EXPORT

Useful for backup or transfer to Batocera already prepared for UMU.
It does not include every component needed on an unprepared machine.

SELF-CONTAINED / SHAREABLE PACKAGE

Includes the runner, UMU, required runtime, installer and checks for another
Batocera installation, including offline use. Downloading and compression
can take time and substantial free space.
The recipient extracts the package, runs its installer on Batocera, then
selects the runner for their game in EmulationStation.

Neither export includes games or saves. A runner export is not a full backup
of your Batocera configuration. Managed exports check the runner files first.

<a id="help"></a>

## Troubleshooting and useful logs

THE GAME DOES NOT START

Check the selected -UMU runner, run diagnostics and compare with a runner
known to work. Record game format, Batocera version and exact runner.
A game update itself may also explain changed behavior.

THE FIRST LAUNCH TAKES TIME

Runtime, prefix or shader preparation can take time. Check the log for
progress. Repeated cache deletion can cause repeated compilation.

DATA WAS NOT SYNCHRONIZED

Keep the recovery copy and examine the latest game log before deleting
anything. In direct mode, save synchronization and prefix synchronization
are separate: one can succeed while the other fails. Check progress after
relaunch if the session can be resumed.

WHEN REQUESTING HELP, INCLUDE:

- Game name, format and reproduction steps.
- Batocera version, Toolbox version and full runner name.
- Latest game log and relevant Toolbox log.
- For shutdown problems, wineserver-stop.log when present.

Game logs: /userdata/system/logs/umu-runner/
Toolbox logs: /userdata/system/logs/umu-toolbox/
A launch log is named runner-YYYYMMDD-HHMMSS-PID.log.
runner-guard.log concerns protection; it is not the game's launch log.

From Windows, open Batocera's network share and then system/logs.
Review logs before sharing: they can contain local paths and installation data.

USEFUL LOCATIONS

Toolbox: /userdata/system/umu/toolbox
Runners: /userdata/system/wine/custom
Exports: /userdata/system/umu/exports
Working copies: /userdata/system/umu/materialized-prefixes
External Windows saves: /userdata/saves/windows
Actual save locations depend on the game's configuration.

Project: https://github.com/Thomson67/umu-runner-toolbox
A community tool built on Batocera, UMU and the runner projects.
