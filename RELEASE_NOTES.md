## Français

**UMU Runner Toolbox v0.14.2 · intégration 3.11.1**

Cette version corrige des refus de lancement lors d’un changement de runner, notamment sur Street Fighter 6. Les préfixes et archives peuvent encore contenir des liens vers un runner utilisé sur un autre PC ou désinstallé depuis.

- Le lanceur vérifie les modules 32 et 64 bits selon leur emplacement réel, y compris les composants d’impression 32 bits de `System32/spool`. Il prend aussi en charge les liens relatifs, les modules .NET, DXVK, VKD3D, NVAPI et ICU, les polices alternatives et les fichiers de débogage facultatifs.
- Si le runner choisi ne fournit plus un module système reconnu, la Toolbox peut l’écarter temporairement après vérification. Elle préserve les modifications du jeu et rétablit les liens inchangés. Les contrôles restent actifs en cas de fichier invalide ou d’architecture incompatible.
- La sélection automatique, les lancements directs et les opérations de maintenance bénéficient de ces protections. La Toolbox peut rétablir les liens après une interruption.
- Les jeux homonymes utilisent des dossiers de travail distincts quand leur chemin est identifiable. Pour les exécutables autonomes, chaque runner peut reprendre une copie de l’ancien préfixe vérifié. Les sauvegardes internes évoluent ensuite séparément. Les liens vers les sauvegardes externes restent partagés.

**Nouveau diagnostic** — Dans **Maintenance → Diagnostiquer les changements de runner**, comparez les modèles des runners ou vérifiez un jeu sans le démarrer. Pour une archive `.wsquashfs`, le diagnostic tient compte des bouteilles standard de chaque runner en lecture seule. Le rapport se trouve dans `/userdata/system/logs/umu-toolbox/runner-links.log`.

**Mise à jour** — Fermez les jeux Windows puis utilisez la mise à jour de la Toolbox ou la commande ci-dessous. L’installateur sauvegarde la Toolbox précédente, conserve sa configuration et synchronise les runners gérés éligibles. Gardez vos bouteilles, vos archives et vos fichiers `autorun.cmd`.

## English

**UMU Runner Toolbox v0.14.2 · integration 3.11.1**

This release fixes launch failures after switching runners, including a case affecting Street Fighter 6. A prefix or archive can still refer to a runner installed on another PC or removed since the game was packaged.

- The launcher checks module architecture by location, including 32-bit printing components in `System32/spool`. It also handles relative links, .NET, DXVK, VKD3D, NVAPI and ICU modules, alternative fonts and optional debug files.
- When the selected runner lacks a recognized system module, the Toolbox can temporarily set it aside after verification. It preserves local changes and restores unchanged links. Invalid replacements and architecture mismatches still stop preparation.
- Automatic selection, direct launches and maintenance calls benefit from these checks. The Toolbox can restore links after an interruption.
- Games with identical names get distinct working directories when their paths are available. For standalone executables, each runner can import a copy of the verified legacy prefix. Internal saves then evolve independently. External save links remain shared.

**New diagnostic** — Open **Maintenance → Diagnose runner switching** to compare runner templates or check a game without launching it. For `.wsquashfs` archives the check includes each standard runner bottle in a read-only view. Find the report in `/userdata/system/logs/umu-toolbox/runner-links.log`.

**Updating** — Close Windows games and update through the Toolbox or run the command below. The installer backs up the previous Toolbox, keeps its configuration and synchronizes eligible managed runners. Keep your bottles, archives and `autorun.cmd` files.

## Installation

```bash
curl -fsSL https://raw.githubusercontent.com/Thomson67/umu-runner-toolbox/main/install.sh | bash
```
