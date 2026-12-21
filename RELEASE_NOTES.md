## Français

**UMU Runner Toolbox v0.14.0 · intégration 3.11.0**

- **Sauvegardes directes.** Pour un jeu `.wine` ou `.wsquashfs` avec préfixe séparé, conservez votre ligne `SAVEDIR=` et ajoutez `UMU_DIRECT_SAVE=1` à la ligne `ENV=` de l’`autorun.cmd`. Les sauvegardes peuvent se trouver dans le dossier du jeu ou dans le profil Windows, y compris sous AppData. `UMU_DIRECT_GAME=1` reste facultatif.
- **Verrouillage par dossier.** Une seconde session utilisant cette option ne peut pas ouvrir les mêmes sauvegardes pendant la partie. Sur un partage NFS, activez l’option sur chaque machine et vérifiez que le serveur et les clients prennent en charge le verrouillage distant.
- **Caches par jeu.** Utilisez `CACHEDIR=` pour exclure les caches existants de la copie du préfixe et de la synchronisation au retour. Le jeu y accède directement pendant la session. Le menu indique l’espace temporaire économisé lors de la dernière copie.
- **Écran de chargement.** Dans **Paramètres → Écran de chargement UMU**, affichez la progression estimée après deux secondes, dès le démarrage ou jamais. Prévisualisez un des deux logos fournis ou importez votre PNG.

**Avant la mise à jour**, fermez les jeux. L’installation conserve vos réglages et met à niveau les runners gérés dont l’intégrité est valide. Les sauvegardes et caches directs sont facultatifs. Sauvegardez vos données avant d’activer l’écriture directe, car les modifications et suppressions prennent effet immédiatement.

[Configurer les sauvegardes](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.0/docs/README_FR.md#directsave) · [Caches et écran de chargement](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.0/docs/README_FR.md#loading)

## English

**UMU Runner Toolbox v0.14.0 · integration 3.11.0**

- **Direct saves.** For a `.wine` or `.wsquashfs` game with a split prefix, keep your existing `SAVEDIR=` entry and add `UMU_DIRECT_SAVE=1` to the `ENV=` line in `autorun.cmd`. Saves can live in the game directory or the Windows profile, including AppData. `UMU_DIRECT_GAME=1` remains optional.
- **Per-folder locking.** A second session using this option cannot open the same saves during play. On NFS shares, enable the option on every machine and verify that the server and clients support remote locking.
- **Per-game caches.** Use `CACHEDIR=` to exclude existing caches from prefix copying and return sync. The game accesses them directly during the session. The menu shows estimated temporary space saved on the last copy.
- **Loading screen.** In **Settings → UMU loading screen**, show estimated progress after two seconds, always or never. Preview either bundled logo or import a PNG.

**Close games before updating.** The installer preserves your settings and upgrades managed runners that pass integrity verification. Direct saves and caches are optional. Back up your data before enabling direct writes because changes and deletions take effect immediately.

[Configure direct saves](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.0/docs/GUIDE_EN.md#directsave) · [Caches and loading screen](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.0/docs/GUIDE_EN.md#loading)
