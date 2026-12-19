# UMU Runner Toolbox v0.14.0-test2

## Français

- Avec `UMU_DIRECT_SAVE=1`, le jeu écrit directement dans le dossier `SAVEDIR`, y compris sous AppData. Un verrou exclusif par dossier empêche deux sessions équipées de cette option de jouer sur les mêmes sauvegardes. Pour le NFS, vérifiez le verrouillage distant sur chaque PC. [Guide](docs/README_FR.md#directsave)
- Activez `CACHEDIR=` par jeu pour accéder directement aux caches existants. La copie et la synchronisation retour les excluent. Les montages sont privés à la session.
- Dans **Paramètres → Écran de chargement UMU**, affichez la progression automatiquement après deux secondes, à chaque préparation, ou désactivez-la. Deux logos et un import PNG avec aperçu sont disponibles.
- Le menu indique l’espace de travail économisé à la dernière copie. Les journaux détaillent les exclusions et les refus.
- Fermez les jeux avant de lancer `bash install.sh` depuis le dossier du paquet extrait. L’installation conserve la configuration et met à niveau les runners gérés dont l’intégrité est valide. Testez d’abord avec un jeu et une sauvegarde de la bouteille.

## English

- With `UMU_DIRECT_SAVE=1`, the game writes directly to `SAVEDIR`, including AppData. An exclusive per-directory lock prevents two opted-in sessions from using the same saves simultaneously. On NFS, verify remote locking on each PC. [Guide](docs/GUIDE_EN.md#directsave)
- Use `CACHEDIR=` per game to access existing caches directly. Both copy directions exclude those folders. Cache mounts stay private to the game session.
- **Settings → UMU loading screen** offers automatic display after two seconds, always and disabled modes. Choose either bundled logo or import a PNG and preview the result.
- The menu estimates temporary space saved on the last copy. Logs identify selected and rejected paths.
- Close games and run `bash install.sh` from the extracted package directory. The installer preserves settings and upgrades managed runners that pass integrity verification. Try one backed-up bottle first.

## v0.13.22

## Français

**UMU Runner Toolbox v0.13.22 · intégration 3.10.22**

- **Changement de runner.** La Toolbox vérifie le préfixe utilisé au lancement et laisse les autres préfixes du même jeu intacts. Pour les liens vers des modules Wine reconnus, elle privilégie les fichiers du runner sélectionné et vérifie leur architecture, y compris dans les anciens dossiers `lib64`.
- **Correction du retour immédiat à EmulationStation.** Certains runners ont remplacé `winegstreamer.dll` par `winedmo.dll`. La Toolbox vérifie le préfixe par défaut du runner et l’architecture du module avant de retirer les anciens liens système. Le lancement de **Sonic Racing: CrossWorlds** en `.wsquashfs` avec GE-Proton11-16-UMU a été confirmé sur Batocera 43.1 Xorg.
- **Maintenance et diagnostic → Analyser les liens Windows du préfixe.** Le rapport en lecture seule compte les liens absolus et relatifs par runner et signale les cibles manquantes. Sélectionnez un dossier `.wine` ou un préfixe déjà monté.
- **Installation et maintenance.** La mise à jour évite d’écraser des fichiers partagés entre runners. La désinstallation détecte mieux les runners en cours d’utilisation.

**Artitux et LinUwUx sur 43.1 Xorg.** Le profil prend en charge l’image du 29/05/2026 à 04:36, noyau 6.18.16, sur CPU AMD compatible x86-64-v3 avec SVM activé. La Toolbox vérifie aussi l’empreinte du noyau et le niveau CPU. L’image officielle 43.1 x86-64-v3 du 28/05 reste à tester sur machine.

**Précautions.** Seuls les jeux qui activent ces modes chargent les deux modules externes avec les privilèges du noyau. Fermez les machines virtuelles avant de jouer. Une défaillance peut bloquer Batocera ou interrompre les écritures. Redémarrez si le déchargement des modules ou la restauration de KVM échoue. Utilisez des bibliothèques de confiance.

[Guide et mise à jour](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.22/docs/README_FR.md) · [Configurations testées](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.22/toolbox/artitux/README.md)

## English

**UMU Runner Toolbox v0.13.22 · integration 3.10.22**

- **Switching runners.** The Toolbox checks the prefix actually used at launch and leaves other runners’ bottles for the same game alone. It prefers matching Wine modules from the selected runner, checks their architecture and supports legacy `lib64` layouts.
- **Immediate return to EmulationStation.** Some runners have replaced `winegstreamer.dll` with `winedmo.dll`. The Toolbox checks the runner’s default prefix and the module architecture before removing obsolete system links. **Sonic Racing: CrossWorlds** launched successfully from `.wsquashfs` with GE-Proton11-16-UMU on Batocera 43.1 Xorg.
- **Maintenance and diagnostics → Check Windows links in a prefix.** The read-only report counts absolute and relative links by runner and flags missing targets. Select a `.wine` directory or an already mounted prefix.
- **Installation and maintenance.** Updates avoid overwriting shared files across runners. Uninstallation now detects active runners more reliably.

**Artitux and LinUwUx on 43.1 Xorg.** The profile supports the 2026/05/29 04:36 build with kernel 6.18.16 on AMD CPUs with x86-64-v3 support and SVM enabled. The Toolbox checks the kernel image hash and CPU level. The official 43.1 x86-64-v3 image dated May 28 still needs a hardware test.

**Precautions.** Only games that opt in load the two external modules with kernel privileges. Close virtual machines before playing. A fault can freeze Batocera or interrupt writes. Restart if module removal or KVM restoration fails. Use trusted libraries.

[User guide and updates](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.22/docs/GUIDE_EN.md) · [Tested configurations](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.22/toolbox/artitux/README.md)
