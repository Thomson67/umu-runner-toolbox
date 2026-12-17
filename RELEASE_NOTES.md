## Français

**UMU Runner Toolbox v0.13.21 · intégration 3.10.21**

- Artitux et LinUwUx s’activent jeu par jeu depuis la ligne `ENV=` de `autorun.cmd` avec `UMU_ARTITUX=1` ou `UMU_LINUWUX=1`. Le jeu utilise sa bibliothèque et le runner UMU sélectionné dans EmulationStation. Les formats `.wine` et `.wsquashfs` acceptent un `SAVEDIR` facultatif. Le mode VBS 2.0 se sélectionne avec `ARTITUX_VBS20=1` pour les jeux Artitux qui le demandent.
- Les modules fournis ciblent les images officielles x86-64-v3 sur CPU AMD avec SVM activé. Le lancement a été testé sur Batocera 44 (noyau 7.2.8). Pour la 43.1 (6.18.16), les empreintes et le vermagic ont été vérifiés. La validation sur machine reste à faire. La Toolbox affiche le motif si la configuration est incompatible.
- Ces modes chargent deux modules avec les privilèges du noyau et libèrent temporairement KVM. Fermez vos machines virtuelles. Une défaillance peut bloquer Batocera ou interrompre les écritures. Redémarrez si le déchargement des modules ou la restauration de KVM échoue. Le jeu tourne sous le compte `nobody`. Choisissez une bibliothèque de jeu de confiance.

[Configurations testées, dont SONIC X SHADOW GENERATIONS avec LinUwUx](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.21/toolbox/artitux/README.md#jeux-test%C3%A9s-avec-linuwux)

## English

**UMU Runner Toolbox v0.13.21 · integration 3.10.21**

- Enable Artitux or LinUwUx per game with `UMU_ARTITUX=1` or `UMU_LINUWUX=1` on the `ENV=` line in `autorun.cmd`. The game uses its own library and the UMU runner selected in EmulationStation. Both `.wine` and `.wsquashfs` support an optional `SAVEDIR`. Use `ARTITUX_VBS20=1` for Artitux games requiring VBS 2.0.
- The module bundles target official x86-64-v3 images on AMD CPUs with SVM enabled. Game launches were verified on Batocera 44 (kernel 7.2.8). The 43.1 (6.18.16) bundle has verified hashes and vermagic. Hardware validation is pending. The Toolbox explains incompatible configurations at launch.
- These modes load two kernel-privileged modules and temporarily release KVM. Close running virtual machines first. A fault can freeze Batocera or interrupt writes. Restart if module removal or KVM restoration fails. The game runs as `nobody`. Use a game library you trust.

[Tested configurations](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.13.21/toolbox/artitux/README.md#jeux-test%C3%A9s-avec-linuwux)
