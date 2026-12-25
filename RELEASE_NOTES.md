## Français

**UMU Runner Toolbox v0.14.1 · intégration 3.11.0**

La Toolbox reconnaît désormais l’[image officielle Batocera 44 Xorg](https://mirrors.o2switch.fr/batocera/x86_64/stable/44/) du 16/11/2026 à 12:25 (`x86_64`, Linux 7.2.8) pour les jeux configurés avec Artitux ou LinUwUx. Cette image pouvait afficher « Aucun lot Artitux compatible avec cette machine » avant le lancement.

- **Mise à jour.** Fermez les jeux UMU puis mettez à jour la Toolbox. Vous pouvez conserver votre runner, votre archive et votre fichier `autorun.cmd`.
- **Conditions.** Processeur AMD compatible x86-64-v3 avec SVM activé. La Toolbox contrôle l’empreinte du noyau et le niveau CPU avant de charger les modules v44 existants.
- **Validation.** Les CRC des 68 symboles requis par `artitux_kmod` et des 29 symboles requis par `cpuid_fault_emulation` correspondent au noyau officiel. Le lancement et la restauration de KVM sur cette image restent à confirmer sur machine.

**Précautions.** Fermez les machines virtuelles avant de jouer. Ces modes libèrent temporairement KVM et chargent des modules externes dans le noyau. Une défaillance peut bloquer Batocera ou interrompre les écritures. Si KVM ne revient pas après la fermeture du jeu, redémarrez Batocera.

[Images prises en charge et résultats des essais](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.1/toolbox/artitux/README.md)

## English

**UMU Runner Toolbox v0.14.1 · integration 3.11.0**

The Toolbox now recognizes the [official Batocera 44 Xorg image](https://mirrors.o2switch.fr/batocera/x86_64/stable/44/) dated 2026/11/16 12:25 (`x86_64`, Linux 7.2.8) for games configured with Artitux or LinUwUx. The compatibility check could previously stop these games before launch.

- **Update.** Close UMU games and update the Toolbox. Keep your runner, game archive and `autorun.cmd`.
- **Requirements.** An AMD CPU with x86-64-v3 support and SVM enabled. The Toolbox checks the kernel hash and CPU capabilities before loading the existing v44 modules.
- **Verification.** All 68 symbol CRCs for `artitux_kmod` and all 29 for `cpuid_fault_emulation` match the official kernel. Game launch and KVM restoration on this image still need hardware testing.

**Precautions.** Close virtual machines before playing. These modes temporarily release KVM and load external kernel modules. A fault can freeze Batocera or interrupt writes. Restart Batocera if KVM fails to return after the game closes.

[Supported images and test results](https://github.com/Thomson67/umu-runner-toolbox/blob/v0.14.1/toolbox/artitux/README.md)
