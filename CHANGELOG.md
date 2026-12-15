# Changelog

Format basé sur [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/); versionnage [SemVer](https://semver.org/lang/fr/).

## [Non publié]

## [0.2.0-beta.15] - 2026-12-15

### Corrigé
- Bloc FBD: les paramètres InOut sont donnés au bloc par des éléments `InOutParameter` (argument), plus par des fils (Studio: «Unknown parameters have wires» / «Argument required»).
- Bloc FBD: les paramètres InOut n’ont plus d’ExternalAccess (Studio 5000 refusait l’import: «Incompatible External Access Value»).

## [0.2.0-beta.14] - 2026-12-15

### Modifié
- Anglais (phase 3, tranche 2): les avis du bandeau (standard non installé, version du standard, tags du scanner) sont traduits.

## [0.2.0-beta.13] - 2026-12-15

- **Version FBD (schéma à blocs) avec un bloc « tout inclus »**: `plc/make_l5x.py --language fbd` (ou `all`, maintenant le défaut) génère `DNET_Diag_AOI.L5X`, une **Add-On Instruction** qui contient toute la logique (ST à l'intérieur), `DNET_Programme_FBD.L5X` (programme avec une routine FBD d'une feuille: le bloc, ses broches reliées au scanner et aux tags du standard, et son tag d'instance `DNET_Diag_Inst`) et `DNET_STATUS_fbd.L5X` (la routine seule, même enveloppe qu'un export de Studio 5000 v36). Les tags restent dans le programme: DNET Tool les lit comme pour le ST et le ladder. Format écrit d'après le schéma L5X publié par des projets tiers (ordre des éléments d'une feuille, attributs de `IRef`, `Block`, `Wire`, `AddOnInstruction`) et un export FBD vide de Studio 5000 v36.03; les manuels de Rockwell n'ont pas pu être lus (accès refusé). **Non essayé dans Studio 5000**: à valider sur une copie du projet. Les fichiers FBD sont écrits en version 36.00 (`--sw-revision` pour une autre version). Le guide PDF a une section 3c.

- **Guide d'installation en PDF dans le logiciel**: *Aide ▸ Guide d'installation du standard automate* ouvre maintenant le **PDF** (`Standard automate\Instructions_installation_automate.pdf`, installé avec l'outil) au lieu du fichier `.md`. Sans l'installateur (version portable), il ouvre la page des releases où le PDF est dans le paquet `DNET-Standard-automate.zip`. Le raccourci du menu Démarrer pointe aussi vers le PDF, et les messages de l'outil renvoient au guide PDF.

## [0.2.0-beta.12] - 2026-12-14

- **Import Studio 5000 v36 corrigé (ladder)**: le L5X du programme redéfinissait le type `DNET_Event` en mode « Context », ce qui faisait planter Logix Designer V36.03 (erreur 0x80004003, « Invalid pointer »), même avec une seule échelle vide. Les programmes ST et ladder **font maintenant référence** au type, comme un export de Studio 5000 (importer d'abord `DNET_Event_UDT.L5X`). Essai réel: le programme ladder s'importe sur Studio 5000 v36.03. Le guide PDF précise que `DNET_tags.csv` ne sert qu'à la méthode alternative (son scope est le programme existant).

## [0.2.0-beta.11] - 2026-12-14

- **Import Studio 5000 (ST) corrigé**: les lignes vides de la routine ST étaient écrites sans bloc CDATA et Logix Designer refusait le fichier (« Line 69: Required CDATA for element 'Line' was missing », erreur 12740, rapportée sur Studio 5000 v36). Un test vérifie maintenant que chaque `Line`, `Text` et `Description` des L5X générés a son CDATA. Le programme ladder, lui, a fait planter Logix Designer V36.03 (erreur 0x80004003) lors d'un essai: cause pas encore trouvée, à diagnostiquer avec un nouvel essai.

## [0.2.0-beta.10] - 2026-12-14

- **Langue English, phase 3 (début)**: les en-têtes de tous les tableaux (noeuds, journal, session, statistiques, historique, diagnostic, codes) et les états (« EN DÉFAUT », « Avertissement », gravités) s'affichent en anglais. Restent en français: les bannières et messages calculés, les rapports PDF et les textes d'explication des codes.

## [0.2.0-beta.9] - 2026-12-14

- **Langue English, phase 2**: les réglages du site (Général, Connexion, Automate, Noeuds, Options), « Mon entreprise », les fenêtres de mise à jour et À propos, l'import EDS, le panneau des sites et les libellés fixes de la fenêtre principale s'affichent en anglais quand *Options ▸ Langue* est sur English (redémarrage requis). Les en-têtes de tableaux, les bannières calculées, les rapports PDF et les messages d'erreur restent en français pour l'instant (phase 3). Un test vérifie que chaque texte traduisible a son équivalent anglais.

## [0.2.0-beta.8] - 2026-12-14

- **Mises à jour: erreur de certificat HTTPS corrigée**: sur certains postes Windows, la vérification échouait avec « CERTIFICATE_VERIFY_FAILED … unable to get local issuer certificate ». L'outil valide maintenant le certificat de GitHub avec le **magasin de certificats de Windows** (paquet `truststore`) et, à défaut, avec le magasin de Python complété par `certifi`; seul un échec de certificat déclenche l'essai suivant (la validation n'est jamais désactivée). Le message d'erreur explique la cause probable (proxy ou pare-feu qui inspecte le trafic, certificats racine à jour) et la fenêtre propose **Voir sur GitHub** pour télécharger à la main.

## [0.2.0-beta.7] - 2026-12-14

- **Standard automate en ST ou en ladder**: `plc/make_l5x.py --language st|ladder|both` génère la routine en texte structuré (comme avant) et/ou en **ladder** (259 échelles en texte neutre à coller, plus un L5X de routine expérimental). Les deux versions utilisent les mêmes tags; le ladder est vérifié par un simulateur dans les tests (même comportement que le ST). Non essayé dans Studio 5000: à valider sur une copie du projet.
- **Programme à importer**: le paquet contient maintenant `DNET_Programme_ST.L5X` et `DNET_Programme_Ladder.L5X`, un **programme complet** (`DNET_Diag`, tags et routine inclus) qu'on importe d'un clic droit sur une tâche (*Import Program…*): aucune modification de la logique existante, pas de JSR. Le nom se règle avec `--import-program`; le champ *Programme* des réglages du site doit porter ce nom. Les fichiers `DNET_programme_complet*.L5X` sont remplacés. Non essayé dans Studio 5000; la méthode « ajouter une routine » reste disponible.
- **Guide PDF d'installation** dans le paquet automate (`Instructions_installation_automate.pdf`), généré avec le scanner, le programme et le profil réellement utilisés; il aide à choisir ST ou ladder et donne la marche à suivre. Il est aussi installé dans le dossier « Standard automate ».
- **Compatibilité entre versions Rockwell**: la disposition des tags du scanner est décrite par des **profils** (`plc/scanner_profiles.json`: registre de défaut en octets `sdn_sint` ou en mots `sdn_int`, option `--profile`); le paquet publié contient les deux jeux de fichiers. Côté outil, la clé **`scanner_tags`** des réglages du site permet de changer les chemins de tags du scanner lus par DNET Tool (voir docs/STANDARD.md, section 2b).

## [0.2.0-beta.6] - 2026-12-14

- **Interface en anglais, phase 1**: **Options ▸ Langue** permet de choisir Français ou English (appliqué au prochain démarrage; le français reste par défaut). Cette première phase traduit les **menus, la barre d'outils, les onglets et l'état de connexion**. Le reste (dialogues, rapports PDF, messages) est encore en français et sera traduit dans les versions suivantes.

## [0.2.0-beta.5] - 2026-12-08

- **Import d'un fichier EDS**: dans les réglages du site, onglet **Noeuds**, **Importer un fichier EDS…** lit la section `[Device]` (ProdName, Catalog, VendName, ProdTypeStr, révision) et complète le nom et la description du noeud choisi, sans écraser ce qui est déjà saisi.

## [0.2.0-beta.4] - 2026-12-07

- **Choix du port COM en mode série**: la barre d'outils et les réglages du site proposent une **liste des ports série détectés** (ex. « COM3 — USB Serial Port », triés COM2 avant COM10), relue à chaque ouverture de la liste, avec un bouton **Actualiser** (↻) pour un adaptateur USB-série branché après le démarrage. Le nom du port reste modifiable à la main.

- **Pièces jointes** dans l'historique: l'onglet **Historique** permet de **joindre des photos et des fichiers** (schéma, PDF…) à une note d'intervention (8 par note, 15 Mo chacune). Les photos sont réduites à 1600 px. **Pièces jointes ▾** les ouvre ou les retire; les photos des 8 notes récentes sont incluses dans le **rapport PDF**.
- **Sauvegarde complète en .zip**: **Sauvegarder tous les sites…** crée par défaut un `.zip` qui contient la base **et** les pièces jointes; **Restaurer** lit le `.zip` (ou l'ancien `.json`, sans pièces jointes) dans un nouveau dossier, sans rien écraser.

## [0.2.0-beta.3] - 2026-12-07

- **Tendances**: l'onglet **Statistiques** affiche un histogramme des fautes **par jour** (7 ou 30 jours) ou **par heure du jour** (pour repérer le quart de travail ou le démarrage qui pose problème), et les noeuds les plus fréquents de la période. Il se construit avec le journal de l'automate (heures fiables) et les événements enregistrés pendant les connexions, sans compter deux fois la même faute.
- **Alerte visuelle**: **Options ▸ Faire clignoter la barre des tâches à une nouvelle faute** (activé par défaut, Windows) pour repérer l'application quand elle est cachée derrière une autre fenêtre.

## [0.2.0-beta.2] - 2026-12-05

- **Journal de support**: l'application écrit un journal technique (`journaux\dnet_tool.log` dans le dossier de données, 3 x 512 Ko): connexion, perte de l'automate, fautes qui apparaissent ou reviennent, remises à zéro, mises à jour, exports et erreurs internes. **Aide ▸ Copier les infos de support** copie la version, Windows, la configuration technique et les dernières lignes du journal (sans nom de client, de site ni notes); **Aide ▸ Ouvrir le dossier des journaux**.
- **Rapports PDF à ton image**: **Options ▸ Mon entreprise (rapports PDF)…** (nom, coordonnées, logo PNG ou JPEG de 2 Mo maximum) imprime l'en-tête et un pied de page « Préparé par … » avec numéro de page. Le rapport ajoute une section **Depuis la dernière visite** (avant / maintenant, noeuds rétablis, nouveaux ou toujours en défaut, fautes comptées en plus par noeud) quand une visite a été enregistrée pour le site.
- **Exports CSV**: nouveaux **Statistiques par noeud**, **Historique du site** (notes et visites) et **Tout exporter en CSV dans un dossier** (un fichier par sujet, ouvrables dans Excel en français).

## [0.2.0-beta.1] - 2026-12-04

- **Renommé « DNET Tool »** (le dossier de données `%APPDATA%\DNET Diag` est copié automatiquement vers `%APPDATA%\DNET Tool`).
- **Interface Windows classique** (tkinter/ttk natif, plus de CustomTkinter): barre de menus **Fichier / Édition / Affichage / Connexion / Options / Aide**, barre d'outils, barre d'état, panneau des sites à gauche, boîtes de dialogue standard, raccourcis clavier (`F5`, `Ctrl+B`, `Ctrl+F`, `Alt+Entrée`…), thème clair ou sombre.
- **Réglages du site** dans une fenêtre à onglets (Général, Connexion, Noeuds, Options).
- **Mises à jour intégrées**: *Aide ▸ Rechercher les mises à jour…* lit les releases GitHub, affiche les nouveautés, télécharge l'installateur, vérifie sa somme SHA-256 puis l'installe; vérification automatique au démarrage (une fois par jour, désactivable), option pour inclure les préversions.
- **Installateur Windows permanent** (Inno Setup, assistant en français, menu Démarrer, raccourci de démonstration, désinstallation propre, installation sans droits administrateur possible); l'archive portable reste offerte.
- Instance unique (une seule fenêtre à la fois), boîte *À propos*.
- CI: construction de l'installateur et test d'installation / désinstallation silencieuse sous Windows.

## [0.1.0-beta.4] - 2026-12-03

- Langue : toutes les boîtes de dialogue de confirmation et de saisie sont maintenant en français (« Oui/Non », « Annuler »…), au lieu de celles du système qui suivent la langue de Windows; le README affiché par défaut sur GitHub est en français (`README.en.md` pour l'anglais).

- Organisation : panneau **Clients et sites** avec dossiers et sous-dossiers (créer, renommer, déplacer, supprimer, chercher par nom, IP, noeud ou note); chaque site garde ses réglages, ses notes, ses descriptions de noeuds et son historique. Les anciens clients sont repris automatiquement.
- Noeuds : **descriptions / équipement** (colonne dédiée, détail du noeud, rapport PDF, résumé) et **notes du site**.
- Historique : onglet **Historique** (notes d'intervention datées, visites enregistrées) et colonne « Depuis la visite » dans les statistiques.
- Sauvegardes : copie automatique quotidienne (14 jours gardés), **Sauvegarder tout…** et **Restaurer…** (dans un nouveau dossier, sans rien écraser).
- Reset des compteurs **disponible par défaut** (toujours confirmé à l'écran); désactivable par site.
- Surveillance longue : journal de **session persistant** par site (relu à l'ouverture, 5000 événements max), piste « intermittent » quand un noeud tombe 3 fois en moins d'une heure, **mise en veille de Windows empêchée** pendant la connexion (désactivable), historique du noeud dans son détail, bouton « Remplir depuis le réseau » pour la liste des noeuds.

## [0.1.0-beta.3] - 2026-12-02

- Réglages dans l'interface : fenêtre **Réglages du client…** (client, site, connexion Ethernet ou série, scanner, programme, intervalle, noeuds à afficher, noms des noeuds, autorisation du reset). Aucun fichier JSON à créer : chaque client est **mémorisé automatiquement** dans le dossier de données de l'utilisateur, avec un menu pour passer d'un client à l'autre; import/export d'un fichier de réglages facultatif.
- Noeuds : renommage depuis le détail d'un noeud, filtre « seulement les noeuds en défaut », client et site dans l'en-tête et le titre.
- Nouveaux onglets : **Réseau** (carte des 64 adresses), **Session** (changements notés pendant la connexion, heure du PC si l'horloge de l'automate n'est pas fiable, CSV, alerte sonore facultative), **Statistiques** (fautes par noeud, durées moyenne et totale) et **Diagnostic** (pistes à vérifier : cause commune quand plusieurs noeuds tombent ensemble, codes 72 et 78, adresses consécutives, fautes intermittentes, scanner idle ou en bus-off, horloge de l'automate).
- Horloge : avertissement quand l'horloge de l'automate diffère de celle du portable de plus de 5 minutes ou n'est pas réglée.
- Rapports : le rapport PDF et le résumé copiable incluent les pistes de diagnostic.

- Correctif : une heure d'automate antérieure à l'an 2000 (horloge non réglée au moment de la faute, ex. 1998-01-01) est marquée « (?) » et n'est plus convertie en une durée de 29 ans; l'état de faute du noeud reste affiché.

## [0.1.0-beta.2] - 2026-12-02

- Correctif : si seul le tag `DNET_StdVersion` manque dans l'automate, l'outil n'affiche plus « Standard non installé » : les autres tags sont lus et affichés, avec un avertissement précis sur le tag de version.

- Release : le workflow peut aussi être lancé à la main depuis GitHub (*Run workflow*), qui crée le tag à la publication.

## [0.1.0-beta.1] - 2026-12-02

- Outil : lecture EtherNet/IP d'un scanner DeviceNet 1769-SDN/B (CompactLogix, ControlLogix ou module distant), état global DeviceNet, grille des noeuds avec détail cause probable et action recommandée, journal des 20 dernières fautes avec heures d'apparition et de disparition et durées calculées sur l'heure de l'automate, onglet Scanner et dictionnaire des codes avec recherche.
- Liaison série : DF1 point à point (RS-232 ou adaptateur USB-série) par CIP encapsulé dans PCCC 0Bh, BCC ou CRC, lectures par blocs sous la limite de 244 octets; journal relu seulement quand il change.
- Sécurité d'usage : lecture seule par défaut, bouton Reset compteurs actif seulement avec `"write_enabled": true` et confirmation; mode `--demo` sans automate, reconnexion automatique, standard absent ou plus récent signalé sans plantage.
- Exports : CSV du journal et des compteurs, rapport PDF, résumé copiable pour le rapport d'intervention; mode sombre et clair.
- Standard automate : UDT `DNET_Event`, tags, routine ST de référence et `make_l5x.py` (UDT L5X, tags CSV, routine `.st`, L5X complet expérimental); procédure dans `docs/STANDARD.md`.
- Installation : exécutable Windows autonome (non signé) et paquet du standard automate dans les releases; aucune dépendance côté automate au-delà du standard v1.
- Limites de cette préversion : lecture des tags de module, de la structure `DNET_Log`, liaison série DF1 et imports Studio 5000 non validés sur un vrai automate; polarité de `DnetPowerDetect` à valider.
