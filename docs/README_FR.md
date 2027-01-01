# UMU Runner Toolbox — le guide pour débuter

Un parcours simple pour installer un runner, jouer et entretenir son installation. Le même guide est disponible hors ligne dans **Documentation / À propos** de la Toolbox.

[English guide](GUIDE_EN.md) · [Projet / détails techniques](../README.md)

- [Bien démarrer : installer et lancer un jeu](#start)
- [Wine, Proton, UMU : comprendre les mots](#basics)
- [Choisir parmi les sept familles de runners](#runners)
- [Essayer Wine Vanilla et TKG](#wine)
- [Les menus : à quoi sert chaque fonction ?](#menus)
- [Compatibilité des jeux : GAMEID et correctifs](#compat)
- [Manettes, affichage et caches graphiques](#controllers)
- [Écran de chargement et caches par jeu](#loading)
- [Sauvegardes et copies de travail : que conserve UMU ?](#saves)
- [Sauvegardes directes et verrouillage par dossier](#directsave)
- [Mode direct : pour certains jeux particuliers](#direct)
- [Maintenance : vérifier, réparer, nettoyer](#maintenance)
- [Mises à jour, export et partage](#sharing)
- [Dépannage : les bons réflexes et les journaux](#help)

<a id="start"></a>

## Bien démarrer : installer et lancer un jeu

UMU RUNNER TOOLBOX — VOTRE PREMIER LANCEMENT

Vous avez un jeu Windows dans Batocera ? La Toolbox prépare des runners
Wine et Proton pour UMU. Lancez votre jeu depuis EmulationStation,
comme d'habitude. Il n'est pas nécessaire de garder la Toolbox ouverte.

1. Ouvrez Ports > UMU Runner Toolbox.
2. Choisissez Installer un runner UMU, puis une famille et une version.
   Pour commencer, GE-Proton est un choix généraliste.
3. Laissez le téléchargement et la préparation se terminer.
4. Revenez à votre jeu Windows dans EmulationStation et ouvrez ses options
   avancées. Sélectionnez le runner installé, dont le nom se termine par -UMU.
5. Lancez le jeu. Au premier démarrage, la préparation peut être plus longue.
6. Faites une sauvegarde en jeu, quittez puis relancez pour vérifier le résultat.

Installer un runner ne l'affecte pas automatiquement à tous vos jeux. Vous
pouvez conserver plusieurs versions et choisir celle qui convient à chaque jeu.

À prévoir : une connexion Internet pour les téléchargements et suffisamment
d'espace pour le runner, le runtime et les données de travail. La taille varie
selon les versions et les jeux. Fermez les jeux avant installation ou maintenance.

Pour installer la Toolbox elle-même depuis un terminal Batocera :
https://github.com/Thomson67/umu-runner-toolbox
Le README du projet donne la commande d'installation de la version stable.

<a id="basics"></a>

## Wine, Proton, UMU : comprendre les mots

LE PETIT LEXIQUE

Wine : permet à des programmes Windows de fonctionner sous Linux.

Proton : s'appuie sur Wine et d'autres composants destinés aux jeux, notamment
pour traduire leurs appels graphiques. Ce n'est pas une installation de Windows.

Runner : la version de Wine/Proton choisie pour lancer votre jeu. Deux runners
peuvent donner des résultats différents sur un même jeu.

UMU lance Wine ou Proton hors de Steam dans un environnement Linux dédié.
La Toolbox installe et relie ces éléments à Batocera.

Le runtime Steam fournit des bibliothèques Linux à Wine et Proton via UMU.
Il ne s'agit pas du client Steam ; vous n'avez pas à ouvrir Steam pour jouer.

Préfixe Wine : petit environnement Windows propre au jeu : registre, disque C:,
composants et paramètres. Il peut aussi contenir des sauvegardes.

Bouteille : espace de modifications utilisé par Batocera, notamment pour les
jeux compressés. L'archive reste compressée, les changements sont stockés à côté.

Shader/cache graphique : données préparées pour afficher le jeu. Les conserver
peut éviter de répéter une partie de la compilation aux lancements suivants.

La UMU Runner Toolbox gère les runners et leur intégration. Pour préparer,
modifier ou recompresser vos jeux, Ultimate Wine Toolbox est un outil distinct.

<a id="runners"></a>

## Choisir parmi les sept familles de runners

CHOISIR SANS SE PERDRE

GE-Proton
Le point de départ généraliste du menu : correctifs de compatibilité et de
lecture vidéo. Si vous découvrez UMU, commencez par cette famille.

GDK-Proton
Une variante orientée WineGDK et les jeux utilisant Microsoft GDK. À essayer
pour ce besoin particulier. Cela ne garantit pas le fonctionnement du Microsoft
Store, des abonnements ou des services de connexion Microsoft.

Proton-CachyOS
Une autre famille avec ses propres changements et options. La Toolbox propose
les versions Steam Linux Runtime prises en charge. À comparer pour un jeu
précis ; le nom ne garantit pas de meilleures performances sur votre machine.

Proton-EM
Une variante proposant ses propres adaptations, notamment autour de l'affichage
selon la version. Les possibilités Wayland/HDR dépendent aussi de Batocera,
des pilotes et de votre écran. Choisir ce runner n'active pas tout à lui seul.

DW-Proton
Une alternative communautaire avec ses propres modifications. À tester si
vous cherchez une autre combinaison pour un jeu difficile.

Wine Vanilla et Wine TKG
Deux variantes de Wine compilées par Kron4ek, avec leurs propres DLL
graphiques. Consultez « Essayer Wine Vanilla et TKG » pour tester la 11.18.

LA BONNE MÉTHODE

- Gardez le runner avec lequel votre jeu fonctionne déjà.
- Testez une autre version si vous avez un problème concret.
- Changez un seul réglage à la fois et notez le résultat.
- Conservez l'ancien runner tant que le nouveau n'est pas validé.

Une version plus récente peut corriger un jeu et en perturber un autre.
Les numéros ne se comparent pas directement entre familles. Changer de runner
peut modifier le préfixe du jeu : pour un jeu important, sauvegardez d'abord
ses données persistantes. Revenir à l'ancien runner ne restaure pas ces données.

Projets sources et notes de versions :
GE-Proton : https://github.com/GloriousEggroll/proton-ge-custom
GDK-Proton : https://github.com/Weather-OS/GDK-Proton
CachyOS : https://github.com/CachyOS/proton-cachyos
Proton-EM : https://github.com/BananaWorks07/Proton
DW-Proton : https://github.com/dawn-winery/dwproton-mirror
https://github.com/Kron4ek/Wine-Builds/releases

<a id="wine"></a>

## Essayer Wine Vanilla et TKG

Wine Vanilla utilise les sources de WineHQ compilées par Kron4ek. Wine TKG
ajoute les correctifs du projet TKG. Ces deux familles utilisent UMU 1.4.0
ou plus récent et le Steam Runtime 4. Elles fonctionnent sans dépendre d’un
autre runner Proton. ProtonFixes et les options propres à Proton ne s’y
appliquent pas.

La branche test-wine propose ces familles à partir de la version 0.15.0-test1.
Fermez les jeux Windows puis sauvegardez le préfixe et les données de votre
jeu avant l’essai. Pour installer la version de test depuis un terminal
Batocera x86-64, utilisez le compte root.

```bash
curl -fsSL https://raw.githubusercontent.com/Thomson67/umu-runner-toolbox/test-wine/install.sh | UMU_INSTALL_CHANNEL=test-wine bash
```

Dans Ports > UMU Runner Toolbox > Installer un runner UMU, sélectionnez
Wine Vanilla, puis 11.18. Dans les options avancées du jeu sous
EmulationStation, choisissez Wine-Vanilla-11.18-UMU. Testez le lancement,
une sauvegarde, la sortie avec Hotkey + Start et la reprise de la partie.

Vous pouvez aussi consulter les deux catalogues et installer la version
11.18 depuis le terminal.

```bash
cd /userdata/system/umu/toolbox
./umu-toolbox.sh --list-wine vanilla
./umu-toolbox.sh --list-wine tkg
./umu-toolbox.sh --install-runner Wine-Vanilla-11.18-UMU
```

Pour une autre version, reprenez le nom exact de la troisième colonne.
Le catalogue parcourt toutes les pages de versions de Kron4ek et reste en
cache pendant une heure. Quand les deux compilations existent, la version
sans suffixe utilise WoW64. Choisissez par exemple 11.18-amd64 pour installer
la compilation classique à côté de la 11.18. Elle peut nécessiter des
bibliothèques Linux 32 bits. Les archives
staging-tkg font partie de TKG. Les versions Staging seules sont exclues.

Si l’éditeur ne publie aucune empreinte SHA-256 pour l’archive Wine, le menu
demande une confirmation supplémentaire. Ajoutez --allow-legacy à la fin de la
commande d’installation uniquement si vous acceptez ce risque. La taille et la structure seules ne
garantissent pas l’intégrité du contenu.

La Toolbox choisit DXVK selon la version de Wine.

- À partir de Wine 10.1, elle télécharge la dernière version stable.
- De Wine 8.0 à 10.0, elle utilise DXVK 2.6.2.
- De Wine 7.1 à 7.x, elle utilise DXVK 2.3.1.
- Avant Wine 7.1, elle utilise DXVK 1.10.3 et désactive VKD3D-Proton.

Chaque runner dispose de ses propres fichiers graphiques. Au lancement,
la Toolbox place temporairement les DLL dans le préfixe et respecte les
choix explicites de WINEDLLOVERRIDES. Elle restaure les anciens fichiers
à la fermeture de Wine. Pour comparer sans ces DLL, ajoutez
UMU_WINE_GRAPHICS=0 à la ligne ENV= du jeu dans autorun.cmd. Retirez
ce réglage pour réactiver les composants du runner.

Les pilotes Vulkan, les bibliothèques disponibles et la version du jeu
peuvent influer sur le résultat. Consultez les lignes [umu-wine] du dernier
journal dans /userdata/system/logs/umu-runner/. Si un runner Wine a perdu
sa référence d’intégrité, supprimez puis réinstallez ce runner depuis le menu.

<a id="menus"></a>

## Les menus : à quoi sert chaque fonction ?

LE TOUR DE LA TOOLBOX

Installer un runner UMU
Choisissez une famille, puis une version. La Toolbox télécharge les composants,
contrôle les fichiers et prépare l'intégration. Les versions sont séparées ;
une nouvelle version n'écrase pas automatiquement l'ancienne.

Supprimer un runner
Libère la place occupée par ce runner. Vos jeux et leurs sauvegardes ne sont
pas supprimés. Les jeux qui l'utilisaient doivent recevoir un autre runner.

Exporter / partager
Crée une archive du runner ou un package avec son environnement et installateur.
Le chapitre Partager explique lequel choisir.

Compatibilité des jeux
Permet de vérifier ou corriger l'identité d'un jeu pour ses correctifs ProtonFixes.
Ce n'est pas une liste garantissant que les jeux vont fonctionner.

Maintenance et diagnostic
Vérifie l'installation, répare l'intégration, examine les copies conservées,
nettoie les données temporaires, les journaux ou les protections orphelines.

Mettre à jour la Toolbox
Recherche une release publiée. La mise à jour conserve la configuration locale
et sauvegarde l'ancienne Toolbox. Elle ne remplace pas vos jeux.

Documentation / À propos
Le guide que vous lisez : choisissez un chapitre et faites défiler son texte.

Paramètres
Choix de la langue, taille de police et affichage de la Toolbox, partage des
caches graphiques et conseils pour les manettes Sony. La langue et la police
concernent la Toolbox, pas les jeux. Certains changements d'affichage prennent
leur effet à la prochaine ouverture du terminal.

<a id="compat"></a>

## Compatibilité des jeux : GAMEID et correctifs

IDENTIFIER LE BON JEU

ProtonFixes peut appliquer des adaptations prévues pour un jeu : composants,
options ou réglages de compatibilité. Pour choisir les bons correctifs, UMU
utilise une identité appelée GAMEID et parfois la boutique d'origine, STORE.
Cela ne télécharge pas le jeu et ne donne pas accès à une boutique.

Le fonctionnement normal est automatique. Le résolveur utilise le titre dans
la liste de jeux Windows de Batocera, la base UMU et, lorsque la correspondance
est sûre, les correctifs Steam installés localement. Soignez le titre du jeu
dans EmulationStation ; un nom erroné peut empêcher une bonne identification.

Si aucun jeu n'est identifié, umu-default permet quand même de tenter le
lancement, sans identification spécifique pour les correctifs.

QUAND UTILISER LE MENU COMPATIBILITÉ ?

1. Analysez les correspondances pour repérer les cas ambigus.
2. Choisissez un jeu et vérifiez les propositions : titre, suite, édition,
   boutique. Ne validez pas un autre jeu simplement parce que le nom ressemble.
3. Enregistrez l'association adaptée. Elle passe avant la détection automatique.
4. Relancez le jeu pour tester.

Un utilisateur averti peut saisir un GAMEID umu-* ou un AppID Steam numérique.
Si vous ne connaissez pas l'identifiant, utilisez les propositions vérifiées.
L'analyse seule n'enregistre aucune association. Vous pouvez consulter ou
supprimer une association pour revenir à la détection automatique.

Un correctif peut améliorer la compatibilité, sans garantir qu'un jeu ou ses
services en ligne fonctionnent. N'associez pas toute votre bibliothèque au
hasard : un jeu qui fonctionne ne demande généralement aucune intervention.

Pour sélectionner LinUwUx, ajoutez UMU_LINUWUX=1 à la ligne ENV= du jeu.
Le chargeur cherche LinUwUx.so à côté de l’exécutable. Pour Artitux, utilisez
UMU_ARTITUX=1. SAVEDIR est facultatif. Pour un jeu Artitux VBS 2.0,
ajoutez ARTITUX_VBS20=1 sur la même ligne.

Ces modes chargent temporairement deux modules noyau externes et libèrent
KVM pour la session. Fermez les machines virtuelles et utilisez une bibliothèque
de jeu de confiance. Une défaillance du module peut bloquer Batocera ou
interrompre les écritures. Si KVM ne revient pas, redémarrez Batocera.
Les modules nécessitent un processeur AMD compatible x86-64-v3 avec SVM activé.
La Toolbox reconnaît les images Xorg x86_64 du 16/11/2026 à 12:25
(v44, Linux 7.2.8) et du 29/05/2026 à 04:36 (v43.1, Linux 6.18.16).
Elle vérifie aussi le SHA-256 de /boot/boot/linux et le niveau CPU via la glibc.
Les essais sur machine ont réussi avec la v44 x86-64-v3 et la v43.1 Xorg.
La v44 Xorg et la v43.1 x86-64-v3 restent à tester sur machine.



<a id="controllers"></a>

## Manettes, affichage et caches graphiques

MANETTES

Commencez avec les réglages habituels du jeu. Pour une DualShock 4 ou DualSense
mal reconnue, essayez HIDRAW dans les options avancées du jeu puis relancez.
Le menu Paramètres > Manettes Sony conseille GE-Proton 11-8 ou supérieur.

La Toolbox respecte le comportement du runner et les variables explicites de
l'autorun. Certains jeux prennent directement en charge les manettes Sony,
d'autres attendent une manette Xbox/XInput. Les fonctions haptiques et les
icônes affichées dépendent aussi du jeu, du runner et du mode de connexion.
Il n'est pas nécessaire d'ajouter systématiquement des variables Sony.

AFFICHAGE

La taille de police et le plein écran de Paramètres servent à rendre la Toolbox
plus lisible. Pour la résolution, le plein écran ou les performances d'un jeu,
utilisez ses options et celles de Batocera. Le runner peut aussi influencer
le résultat ; changer plusieurs réglages en même temps complique le diagnostic.

CACHES GRAPHIQUES

Le partage des caches rend les dossiers configurés par Batocera accessibles à
l'environnement UMU. Laissez-le activé pour l'usage normal. Le premier lancement
peut compiler des shaders ; les suivants peuvent profiter des données conservées.

Le réglage de partage permet une comparaison de performances. Il s'applique
au prochain lancement et ne supprime aucun cache. Ce n'est pas un interrupteur
qui désactive tous les caches de Proton ou de Mesa.

Le nettoyage des caches Mesa/RADV est proposé séparément dans Maintenance.
Ils peuvent se reconstruire, avec un coût en temps de préparation et parfois
des saccades temporaires. Ce n'est pas un entretien nécessaire après chaque jeu.

<a id="loading"></a>

## Écran de chargement et caches par jeu

Dans Paramètres > Écran de chargement UMU, choisissez Automatique (après 2 secondes), Toujours ou Désactivé. L’écran se ferme avant le démarrage de Wine. Le pourcentage estime la copie du préfixe. Il peut avancer par paliers. Une copie récupérée ne relance pas cet écran.

Essayez Aperçu pour voir le rendu. Choisissez le logo de la Toolbox, UMU Launcher ou un PNG personnel de 8 Mio maximum et de 4096 pixels maximum par côté. Le logo importé et les préférences sont conservés lors des mises à jour. Sans Pygame ou affichage compatible, le jeu peut démarrer sans cet écran.

Pour éviter de recopier un cache volumineux, ajoutez une ligne distincte dans `autorun.cmd` du jeu .wine ou .wsquashfs. Respectez les majuscules du chemin sur le disque. Exemple pour deux dossiers existants

```ini
CACHEDIR=drive_c/users/steamuser/AppData/Local/larp/cache;drive_c/users/steamuser/AppData/Local/Temp
```

Séparez les dossiers par un point-virgule. Les espaces sont acceptés. Plusieurs lignes `CACHEDIR` sont possibles. Laissez cette option absente pour garder la copie complète. Un répertoire créé au premier lancement devient éligible au lancement suivant.

Réservez cette option aux dossiers temporaires. Les écritures et suppressions du jeu s’y appliquent immédiatement, même en cas d’arrêt brutal. UMU exclut les caches sélectionnés à la copie et au retour. Les autres données et les sauvegardes suivent la procédure habituelle.

Les dossiers doivent se trouver sous `drive_c/users/<profil>/AppData/Local`, LocalLow ou Roaming, ou sous `drive_c/ProgramData/<application>`. Leur nom doit se terminer par cache ou caches, ou être Temp ou tmp. Les redirections, les montages imbriqués et les chevauchements avec `SAVEDIR` sont refusés. Évitez les chemins imbriqués. En cas d’indisponibilité des montages privés, UMU conserve la copie complète. Certains jeux Artitux ou LinUwUx utilisent un préfixe privé ou un compte sans accès en écriture. La copie normale reste alors active.

Le menu affiche le volume estimé des caches exclus de la dernière copie. Le journal `runner-*.log` précise les chemins retenus (cache_bound), les refus (cachedir_ignored) et l’estimation en Kio (runtime_space_cache_excluded_kib). Il s’agit d’espace de travail économisé. Les caches d’origine restent dans la bouteille.

<a id="saves"></a>

## Sauvegardes et copies de travail : que conserve UMU ?

COMPRENDRE OÙ VONT LES CHANGEMENTS

La Toolbox prend notamment en charge les jeux .pc, .wine et .wsquashfs intégrés
au lancement Wine de Batocera. Le détail du stockage dépend du format et de
la configuration du jeu.

Pour les préfixes .wine et les jeux compressés, l'intégration peut préparer
une copie de travail du petit environnement Windows. Le dossier du jeu est
présenté séparément : il n'est pas recopié intégralement à chaque lancement.

À la fermeture, les modifications du préfixe reviennent dans le .wine d'origine
ou la bouteille du jeu compressé. Quand les retours nécessaires ont réussi
et les montages ont été libérés, la copie temporaire est supprimée.
Une sauvegarde externe configurée par Batocera reste distincte de cette copie.

POURQUOI UNE COPIE RESTE-T-ELLE PARFOIS ?

Une coupure, un arrêt brutal ou un échec de synchronisation peut laisser des
changements uniquement dans la copie. Elle est conservée pour éviter de les
perdre. Une copie conservée n'est donc pas une simple poubelle à vider.

Dans Maintenance > Copies UMU conservées, examinez le jeu, le runner, la date,
la place occupée et le journal. Pour reprendre une session récupérable, relancez
le même jeu avec la même version source et le même runner. L'intégration vérifie
que les données correspondent avant de les réutiliser.

Si vous avez remplacé le WSquashFS, changé de runner ou réinstallé l'intégration,
une ancienne copie peut rester séparée. Son avertissement ne prouve pas que
la nouvelle session a échoué. Vérifiez la progression et le dernier journal.

Abandonner une copie supprime ses modifications non rapatriées. Faites-le
seulement après avoir vérifié ce que vous souhaitez conserver. Une copie active
ou encore montée ne peut pas être supprimée par ce menu. Ne forcez pas son
retrait à la main pour contourner un refus : consultez le diagnostic.

HOTKEY + START

Ce raccourci peut interrompre les processus avant leur nettoyage. L'intégration
coordonne la fermeture avec Batocera lorsque le chemin normal est disponible ;
un arrêt forcé peut malgré tout laisser une récupération. Pour vérifier un jeu,
sauvegardez, quittez normalement si possible, puis contrôlez après relancement.

Ces copies ne remplacent pas une sauvegarde personnelle de vos jeux et données.

<a id="directsave"></a>

## Sauvegardes directes et verrouillage par dossier

Fermez le jeu et faites une sauvegarde avant le premier essai. Dans `autorun.cmd` du jeu `.wine` ou `.wsquashfs`, indiquez le dossier utilisé par le jeu. Exemple pour un dossier sous AppData

```ini
SAVEDIR=drive_c/users/steamuser/AppData/Local/AmericasLauncher/shared-saves
ENV=UMU_DIRECT_SAVE=1
```

Gardez une seule ligne `SAVEDIR=` et une seule ligne `ENV=`. Si elle existe, ajoutez `UMU_DIRECT_SAVE=1` aux variables, séparées par un espace. Respectez le nom du profil et les majuscules. Le dossier doit exister au lancement et être accessible en écriture. Vous pouvez utiliser un vrai dossier ou le lien Batocera qui pointe sous `/userdata/saves/windows/`.

Choisissez un sous-dossier du jeu, de Documents, My Documents, Saved Games, AppData (Local, LocalLow ou Roaming) ou d’une application dans ProgramData. Évitez les parents redirigés et les montages imbriqués. Le jeu écrit et supprime immédiatement dans ce dossier. UMU l’exclut des deux sens de copie et ne crée aucune génération de secours.

Le reste du préfixe conserve son fonctionnement habituel. `CACHEDIR=` reste indépendant. Si vous ajoutez `UMU_DIRECT_GAME=1`, il agit sur le chemin du jeu et la sauvegarde directe prend la priorité sur la copie de compatibilité décrite au chapitre suivant.

Sur plusieurs PC, activez cette option sur chacun et vérifiez que le dossier réel est le même partage NFS en lecture-écriture avec verrouillage distant. UMU ne monte pas le NAS. Un second lancement utilisant ce même dossier est refusé. Le fichier caché `.umu-direct-save.lock` reste en place. Le verrou est libéré à la fermeture des processus. Ne supprimez pas ce fichier. Les programmes qui ignorent le verrou peuvent toujours écrire.

Si le verrou ou le montage est indisponible, le jeu ne démarre pas. Dans `runner-*.log`, cherchez `direct_save_bound=`, `direct_save_busy=1` ou `direct_save_refused=`. Après un arrêt forcé, relancez avec la même configuration pour récupérer un éventuel lien du dossier du jeu. Quittez normalement avant de retirer `UMU_DIRECT_SAVE=1`.

<a id="direct"></a>

## Mode direct : pour certains jeux particuliers

À ACTIVER SEULEMENT SI LE JEU EN A BESOIN

Certains jeux supportent mal les chemins de lancement redirigés ou les liens
symboliques de sauvegardes. Le mode direct est un réglage de compatibilité par
jeu, utilisé notamment dans notre essai Forza Horizon 2 / Azimuth.

Dans autorun.cmd, ajoutez UMU_DIRECT_GAME=1 à la ligne ENV= existante.
Si elle n'existe pas, créez une ligne :

ENV=UMU_DIRECT_GAME=1

S'il y a déjà des variables, conservez-les sur cette même ligne ENV= et ajoutez
la nouvelle, séparée par un espace. Ne créez pas plusieurs lignes concurrentes.
Pour revenir au fonctionnement normal, retirez uniquement UMU_DIRECT_GAME=1.
Fermez le jeu avant de modifier ce fichier.

Le mode direct conserve UMU et son environnement. Quand un SAVEDIR pris en charge
se trouve dans le dossier du jeu, il peut remplacer temporairement le lien de
sauvegarde par un vrai dossier, puis rapatrier son contenu et restaurer le lien.
Cela prend de l'espace et un peu de temps selon la taille des sauvegardes.

Une génération précédente peut être gardée dans .umu-direct-previous, dans le
dossier de sauvegardes externe. Elle est distincte des copies de préfixe.
Après une interruption, la reprise dépend des vérifications de la même source
et de l'état enregistré ; les situations incertaines sont conservées pour examen.

Le test FH2 de cette intégration a validé une course, une sauvegarde et un
relancement avec progression conservée, sans avertissement de synchronisation.
Cela ne constitue pas une validation de tous les jeux ni de tous les arrêts.

L'accès au dossier du jeu sur C: est également proposé par l'intégration pour
les formats concernés. Voir C:\game n'impose pas à lui seul le mode direct.

<a id="maintenance"></a>

## Affinité CPU par jeu

Disponible avec l’intégration UMU 3.10.18 et les suivantes. Le wrapper
Batocera règle l’affinité Linux juste avant de démarrer UMU et le runner sélectionné.
Les processus lancés héritent de ce masque. Le réglage choisit les CPU
logiques sur lesquels le jeu peut s’exécuter.

Dans l’`autorun.cmd` du jeu, créez la ligne suivante si `ENV=` est absent.

```ini
ENV=UMU_CPU_AFFINITY=0-14
```

Si `ENV=` existe déjà, ajoutez `UMU_CPU_AFFINITY=0-14` à la suite, séparé par
un espace. Conservez une seule ligne `ENV=`. La modification prend effet
au prochain lancement.

Les CPU logiques sont numérotés à partir de 0. Les plages sont inclusives
et peuvent être combinées avec des identifiants séparés par des virgules.

- `0-14` sélectionne les CPU 0 à 14 inclus, soit 15 CPU logiques. Cette
  valeur a été validée pour Bionic Commando Rearmed sur une machine à 16 CPU logiques.
- `0-3` sélectionne les quatre premiers CPU logiques.
- `0,2,4,6` sélectionne ces quatre CPU précis.
- `0-3,8-11` sélectionne deux plages, soit huit CPU logiques.

Le wrapper retient uniquement les CPU déjà autorisés pour le lanceur.
Le journal `/userdata/system/logs/umu-runner/runner-*.log` indique
`cpu_affinity_requested` et `cpu_affinity_effective`. Si la valeur est invalide
ou qu’aucun CPU demandé n’est autorisé, le lancement se poursuit avec l’affinité
héritée et le journal affiche un avertissement.

Pour revenir au comportement habituel, retirez `UMU_CPU_AFFINITY` de `ENV=`.
Le réglage accompagne l’`autorun.cmd` dans le `.wsquashfs`. La machine qui
l’utilise doit disposer d’un runner UMU avec l’intégration 3.10.18 ou ultérieure.

## Maintenance : vérifier, réparer, nettoyer

LE BON ORDRE EN CAS DE DOUTE

1. Fermez les jeux UMU.
2. Lancez Maintenance > Diagnostic UMU complet.
3. Si le problème concerne l'intégration, utilisez Réparer / mettre à niveau
   l'intégration UMU, puis consultez le résultat.
4. Testez le jeu avant de supprimer des données.

ANALYSER LES LIENS WINDOWS DU PRÉFIXE

Dans Maintenance et diagnostic, choisissez « Analyser les liens Windows du
préfixe ». Indiquez un dossier .wine ou un préfixe déjà monté contenant
drive_c/windows. La Toolbox compte les liens absolus et relatifs par runner
et indique combien de cibles sont introuvables. Cette analyse est en lecture
seule. Elle ne monte pas les fichiers .wsquashfs.

Au lancement, la Toolbox vérifie les modules du runner choisi avant de
réparer les liens reconnus. Elle respecte l’architecture 32 ou 64 bits.
Si la vérification échoue, consultez le dernier journal du jeu dans
/userdata/system/logs/umu-runner avant de modifier le préfixe.

Lors d’un changement de runner, un lien Windows peut viser un module que
le nouveau runner ne fournit pas. Pour les jeux .wine, .wsquashfs et .wtgz
lancés avec une copie de travail, la Toolbox écarte ce lien de la copie
après vérification. Le journal indique le nombre de liens écartés dans
prefix_omitted_modules. Si le jeu ne les remplace pas, les liens d’origine
restent disponibles au prochain changement de runner.

Les contrôles couvrent aussi les liens relatifs, les modules graphiques
et les alias déclarés par Wine. Un lien dont la cible a disparu peut être
rattaché au runner actif si le jeu a laissé sa copie intacte. La Toolbox
conserve les fichiers personnalisés. Une architecture incompatible ou une
cible invalide arrête la préparation et le journal identifie le fichier.

Pour une commande de maintenance comme wineboot ou un préfixe utilisé
directement, la Toolbox enregistre les liens système avant de les écarter
temporairement. À la fermeture, elle rétablit les liens sans écraser les
modifications du jeu. Après une interruption, elle vérifie que le lanceur
précédent est arrêté avant de reprendre cette opération.

Les jeux homonymes utilisent des dossiers de travail distincts quand le
chemin du jeu est identifiable. Pour un exécutable sans préfixe, chaque
runner démarre avec une copie de l’ancien préfixe autonome vérifié, s’il
existe. L’original est conservé. Les sauvegardes internes évoluent ensuite
séparément. Les liens vers des sauvegardes externes restent partagés.

DIAGNOSTIQUER LES CHANGEMENTS DE RUNNER

Fermez les jeux. Dans Maintenance, choisissez le diagnostic des changements
de runner. Le premier choix compare les modèles des runners à jour. Il simule
aussi la disparition du runner d’origine sans toucher aux fichiers installés.
Le second choix contrôle un dossier .wine, un préfixe monté ou une archive
.wsquashfs. Pour une archive, la Toolbox utilise des montages privés en
lecture seule et tient compte des bouteilles standard sous
/userdata/system/wine-bottles/windows/&lt;runner&gt;/&lt;archive&gt;.wine.

Le dernier rapport se trouve dans /userdata/system/logs/umu-toolbox/runner-links.log.
BLOCK indique un refus prévu, RISK un refus possible après désinstallation.
FOREIGN signale un binaire issu d’un autre runner. REPLACE et OMIT indiquent
des remplacements et omissions prévus. SKIP indique un contrôle incomplet,
par exemple si un ancien runner utilise une intégration différente.
Le diagnostic ne démarre pas le jeu. Il ne vérifie ni le registre ni les DLL
installées localement. Un rapport sans alerte couvre les liens examinés.

INTÉGRITÉ ET PROTECTION

Les runners gérés possèdent une liste de contrôle de leurs fichiers importants.
Le diagnostic peut détecter une modification ou un fichier manquant. Pendant
les jeux, les runners sont protégés en lecture seule pour qu'un préfixe ne
modifie pas accidentellement leurs composants partagés.

Le préfixe du jeu reste modifiable. Une alerte d'intégrité n'indique pas à elle
seule un virus. Elle signifie que le runner ne correspond plus à l'état attendu.
La réparation de l'intégration n'est pas une restauration universelle de fichiers
altérés : un runner modifié peut être ignoré et nécessiter une réinstallation.

NETTOYAGE DES DONNÉES UMU

L'outil annonce les catégories et leur taille avant confirmation. Il peut
supprimer des données de travail, comme compatdata, les vues de préfixe et les
copies supprimables. Une nouvelle préparation peut être nécessaire au lancement.
Il conserve notamment les runners, UMU, son runtime et les données de jeu Batocera.
Le nettoyage global est bloqué tant que des copies de récupération restent à
examiner. Les caches graphiques facultatifs sont proposés à part.

NETTOYAGE DES JOURNAUX

Libère les anciens comptes rendus techniques. Exportez ceux d'un problème en
cours avant de les effacer. La Toolbox applique déjà une rotation des journaux.

PROTECTIONS RO ORPHELINES

Retire des protections en lecture seule restées sans session active. Utilisez
cette fonction lorsqu'une protection empêche une opération après un arrêt anormal.
Elle ne sert pas à désactiver durablement la protection des runners.

DÉSINSTALLATION

Les choix ont des portées différentes : Toolbox seule, UMU et ses runners,
ou ensemble complet. Lisez la liste affichée : les deux derniers choix retirent
aussi des données UMU, exports et récupérations. Ne les confondez pas avec la
simple suppression d'un runner. Sauvegardez les données utiles avant validation.

<a id="sharing"></a>

## Mises à jour, export et partage

TROIS CHOSES DIFFÉRENTES À METTRE À JOUR

La Toolbox : les menus et outils de gestion, via la fonction de mise à jour.
L'intégration : les scripts qui relient les runners à Batocera, via la réparation
ou la migration des runners gérés sains lors d'une installation.
Le runner : une nouvelle version de Proton, à installer séparément puis à choisir
pour le jeu. Actualiser la Toolbox ne choisit pas un nouveau Proton pour vos jeux.

UMU et son runtime sont aussi des composants distincts, préparés selon les besoins
de l'installation. Une première préparation peut nécessiter des téléchargements.
Installez les mises à jour avec les jeux fermés : un wrapper déjà lancé n'est
pas remplacé au milieu d'une session.

EXPORTER UN RUNNER SEUL

Archive destinée à une sauvegarde ou un autre Batocera déjà préparé pour UMU.
Elle ne contient pas tout l'environnement nécessaire à une machine vierge.

CRÉER UN PACKAGE AUTONOME / PARTAGEABLE

Inclut le runner, UMU, le runtime requis, un installateur et les contrôles prévus
pour préparer un autre Batocera, y compris hors ligne. La création peut être
longue : le téléchargement et la compression demandent du temps et de l'espace.

Le destinataire extrait le package puis lance son installateur sur Batocera.
Il sélectionne ensuite le runner pour son jeu dans EmulationStation.

Aucun des deux exports n'inclut vos jeux ni leurs sauvegardes. Un export de
runner n'est pas une sauvegarde complète de votre configuration Batocera.
Les fichiers du runner sont contrôlés avant un export géré.

<a id="help"></a>

## Dépannage : les bons réflexes et les journaux

LE JEU NE DÉMARRE PAS

Vérifiez qu'il utilise bien le runner -UMU voulu. Lancez le diagnostic, puis
comparez avec un runner déjà connu pour fonctionner. Notez le format du jeu,
la version Batocera et le runner exact. Une nouvelle version de jeu peut aussi
être à l'origine du changement de comportement.

LE PREMIER LANCEMENT EST LONG

Une préparation du runtime, du préfixe ou des shaders peut prendre du temps.
Consultez le journal pour voir si l'opération avance. N'effacez pas les caches
à chaque essai : cela peut justement provoquer de nouvelles compilations.

LES DONNÉES NE SONT PAS SYNCHRONISÉES

Gardez la copie de récupération. Vérifiez le journal du dernier lancement du
jeu avant de supprimer quoi que ce soit. En mode direct, le retour des sauvegardes
et le retour du préfixe sont deux opérations : l'une peut réussir et l'autre
échouer. Vérifiez votre progression après relancement si le jeu peut être repris.

QUELS FICHIERS FOURNIR POUR OBTENIR DE L'AIDE ?

- Le nom du jeu, son format et les étapes pour reproduire le problème.
- La version Batocera, celle de la Toolbox et le nom complet du runner.
- Le dernier journal du jeu et le journal Toolbox concerné.
- Pour un problème de fermeture : wineserver-stop.log, s'il existe.

Journaux des jeux : /userdata/system/logs/umu-runner/
Journaux Toolbox : /userdata/system/logs/umu-toolbox/
Le journal d'une partie s'appelle runner-AAAAMMJJ-HHMMSS-PID.log.
runner-guard.log sert à la protection : ce n'est pas le journal de votre partie.

Depuis un PC Windows, ouvrez le partage réseau Batocera puis system/logs.
Lisez les fichiers avant de les partager : ils peuvent contenir vos chemins
et des informations sur votre installation.

LES REPÈRES UTILES

Toolbox : /userdata/system/umu/toolbox
Runners : /userdata/system/wine/custom
Exports : /userdata/system/umu/exports
Copies de travail : /userdata/system/umu/materialized-prefixes
Sauvegardes Windows externalisées : /userdata/saves/windows
L'emplacement réel des sauvegardes dépend de la configuration de chaque jeu.

Projet et signalements : https://github.com/Thomson67/umu-runner-toolbox
Cet outil communautaire s'appuie sur Batocera, UMU et les projets de runners.
