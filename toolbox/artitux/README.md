# Artitux et LinUwUx pour les runners UMU

Pour une archive .wsquashfs créée avec Ultimate Wine Toolbox, ajouter UMU_ARTITUX=1 à la ligne ENV de son autorun.cmd. ARTITUX=1 est également reconnu. Si les deux variables sont présentes, UMU_ARTITUX a priorité. SAVEDIR est facultatif. En son absence, Wine utilise le préfixe normal du jeu, y compris pour une archive .wsquashfs. Le runner utilisé est celui sélectionné dans EmulationStation.

Pendant la création dans Ultimate Wine Toolbox, le test démarre le .wine avant le choix de SAVEDIR. Les écritures du jeu dans le préfixe passent par la synchronisation habituelle du runner et peuvent être détectées par la Toolbox à la sortie.

Placer Artitux.so à côté de l'exécutable ou utiliser UMU_ARTITUX_LIBRARY pour indiquer un chemin relatif dans le dossier du jeu. Avant de préparer la session, la Toolbox vérifie la construction de Batocera, l'architecture, le processeur, le noyau et les modules installés. En cas d'incompatibilité, le motif s'affiche à l'écran pendant 20 secondes au maximum et figure dans le journal UMU. Le jeu s'exécute sous le compte nobody. Si SAVEDIR est configuré, le dossier lié par Batocera reste la destination des sauvegardes.

Chaque lot disponible est décrit par modules/<lot>/compat.json avec les empreintes des deux modules. Les deux lots nécessitent un processeur AMD compatible x86-64-v3 avec SVM activé.

| Image Batocera | Noyau | Validation |
| --- | --- | --- |
| 44 x86-64-v3 du 16/11/2026 à 19:17 | 7.2.8 | Lancement de jeux confirmé sur machine |
| [44 Xorg x86_64 du 16/11/2026 à 12:25](https://mirrors.o2switch.fr/batocera/x86_64/stable/44/) | 7.2.8 | Empreinte du noyau, vermagic et CRC vérifiés hors ligne. Chargement, lancement de jeu et restauration de KVM à tester sur machine. |
| 43.1 x86-64-v3 du 28/05/2026 à 21:53 | 6.18.16 | Empreintes et vermagic vérifiés. Chargement, lancement de jeu et restauration de KVM à tester sur machine. |
| 43.1 Xorg x86_64 du 29/05/2026 à 04:36 | 6.18.16 | Sonic Racing: CrossWorlds lancé sur machine. Le déchargement des modules et la restauration de KVM ont également été vérifiés lors de l’essai du profil. |

Chaque image Xorg utilise les modules de la version x86-64-v3 correspondante. Avant le chargement, la Toolbox vérifie le SHA-256 de `/boot/boot/linux` et demande à la glibc de confirmer le niveau CPU x86-64-v3. La version du noyau seule ne suffit pas.

- **44 Xorg** (depuis la v0.14.1) — Les CRC des 68 symboles utilisés par `artitux_kmod` et des 29 symboles utilisés par `cpuid_fault_emulation` correspondent à ceux du noyau officiel. Le fichier `boot/linux` de l’image disque est identique à celui de `boot.tar.xz`. Son empreinte figure dans le [manifeste v44](modules/v44-7.2.8-x86-64-v3/compat.json).
- **43.1 Xorg** (depuis la v0.13.22) — Les CRC des 66 symboles utilisés par `artitux_kmod` et des 29 symboles utilisés par `cpuid_fault_emulation` correspondent à ceux du noyau officiel.

[Identifiant de l’image officielle 43.1 x86-64-v3](https://mirrors.o2switch.fr/batocera/x86-64-v3/stable/43.1/)

Fermez les machines virtuelles avant le lancement. Le superviseur charge les modules pour la session du jeu, puis les décharge et restaure KVM si la session l’avait libéré. Un module externe s’exécute dans le noyau. Une défaillance peut bloquer Batocera et interrompre les écritures en cours. Si la restauration échoue, redémarrez Batocera. Utilisez une bibliothèque de jeu de confiance.

Chaque nouvelle image de Batocera doit être validée avant son ajout à un manifeste. Si le noyau est incompatible avec les modules existants, il faut les recompiler.

### Sources des modules

- `artitux_kmod` provient du répertoire `kmod` d’Artitux v1.1.4. [Source du module](https://github.com/Lumice/artitux/tree/2d642e2fc15b624e63cf2f4a26e6247e67c86b06/kmod)
- `cpuid_fault_emulation` provient de LinuwOwO, avec une correction de restauration des interruptions lors de l’initialisation. [Source du module](https://github.com/loystonpais/linuwowo/tree/edbce651b3816ca08f2c8d243b045caef6710858/cpuid_fault_emulation) · [Correctif de compilation](../../docs/module-sources/cpuid-irq.patch) · [Licence des modules](../../docs/module-sources/COPYING)
- Les lots ont été compilés avec les sources et la configuration du noyau des images officielles. [Batocera 44](https://github.com/batocera-linux/batocera.linux/tree/a3638a92778e8c4a7d2e69fc329ca77e6c901e90) · [Batocera 43.1](https://github.com/batocera-linux/batocera.linux/tree/155c2d8d304cbb53db52e9479dcf683392821d5c)

## Jeux VBS 2.0

Pour un jeu qui demande VBS.cmd, utiliser `ENV=UMU_ARTITUX=1 ARTITUX_VBS20=1` et conserver les autres variables sur cette même ligne. Le compte du jeu demande au module le profil XCR0 prévu par Artitux avant de démarrer UMU. Le journal du runner confirme l'activation par `artitux_kmod_policy=umip xcr0`. Laisser ARTITUX_VBS20 absent pour garder le comportement précédent. Utiliser une bibliothèque Artitux.so compatible VBS 2.0 et un runner pouvant fonctionner sans AVX-512.

[Documentation Artitux v1.1.4](https://github.com/Lumice/artitux/blob/v1.1.4/docs/vbs-2.0.md)

## Diagnostic matériel

Si aucun profil ne correspond, la fenêtre indique le processeur détecté et les critères en échec pour la version exacte de Batocera. Si cette version n’a aucun profil installé, la fenêtre le précise. Le nom commercial du processeur est informatif.

Dans `/userdata/system/logs/umu-runner/runner-*.log`, la ligne `umu_host_check=` contient le diagnostic au format JSON. Pour un refus de compatibilité, `detected` décrit la machine, `reference.expected` indique les valeurs du profil comparé et `reference.failed` liste les écarts. Les lignes `umu_host_alternative=` décrivent les autres profils. Quand la version exacte manque, la référence sert uniquement à la comparaison.

Pour `flags.svm`, `true` signifie que Linux signale SVM, `false` que la liste des fonctions du CPU ne contient pas SVM et `null` que la liste est indisponible. Ces informations ne suffisent pas à déterminer le réglage du BIOS.

## Diagnostic LinUwUx

Avec `UMU_LINUWUX=1`, ajouter `LINUWUX_DEBUG=1` à la ligne `ENV=` pour un essai. Le journal UMU indique le chemin du fichier sous `linuwux_log=`. Le compte du jeu écrit les traces dans son dossier personnel et le fichier reste consultable après la fermeture. Retirer `LINUWUX_DEBUG=1` une fois le diagnostic terminé.

Pour LinUwUx, `UMU_LINUWUX=1` sélectionne directement `LinUwUx.so` à côté de
l’exécutable. Si plusieurs sélecteurs sont présents, cette valeur a priorité.
Les configurations existantes avec `UMU_ARTITUX=1` et
`UMU_ARTITUX_LIBRARY=LinUwUx.so` restent prises en charge.

## Jeux testés avec LinUwUx

| Jeu | Batocera | Runner UMU | Version de LinUwUx | Réglage dans `autorun.cmd` | Résultat |
| --- | --- | --- | --- | --- | --- |
| Beyond Good & Evil – 20th Anniversary Edition | 44 | `GE-Proton11-16-UMU` | [v26.09.28.4](https://github.com/brcly/linuwux-runtime/releases/tag/v26.09.28.4) | `UMU_LINUWUX=1` sur la ligne `ENV=` | Lancement confirmé sur machine |
| Sonic Racing: CrossWorlds | 43.1 Xorg du 29/05/2026 à 04:36 | `GE-Proton11-16-UMU` | Version non relevée | LinUwUx | Lancement confirmé en `.wsquashfs` après correction des liens multimédias. |
| Sonic Racing: CrossWorlds | 44 | `Proton-CachyOS-11.0-20261015-UMU` | `v26.09.16` | `UMU_LINUWUX=1` | Lancement confirmé en `.wine`. |
| Lost in Random | 44 | `GE-Proton11-16-UMU`, `Proton-CachyOS-11.0-20261015-UMU` | `v26.09.28.4` | `UMU_LINUWUX=1` | Le jeu atteint le menu, mais certains lancements se figent avant son affichage. |
| Sonic Superstars | 44 | `Proton-CachyOS-11.0-20261015-UMU` | Bibliothèque de l’essai *Sonic Racing: CrossWorlds* | Sélection de `LinUwUx.so` | Échec avant le menu avec cette configuration. Le journal Wine signale un appel à `NtSetSystemEnvironmentValueEx` non implémenté. |
| SONIC X SHADOW GENERATIONS | 44 | Non relevé | Version non relevée | LinUwUx | Lancement confirmé sur machine. |

## Jeux testés avec Artitux

| Jeu | Batocera | Runner UMU | Réglage sur la ligne `ENV=` | Résultat |
| --- | --- | --- | --- | --- |
| Rayman Legends Retold | 44 | `GE-Proton11-16-UMU` | `UMU_ARTITUX=1` | Lancement confirmé depuis EmulationStation en `.wine` et en `.wsquashfs`. |
| Rayman Origins Enhanced Edition | 44 | Version non relevée | `UMU_ARTITUX=1 ARTITUX_VBS20=1` | Lancement confirmé depuis EmulationStation avec le profil VBS 2.0. |
