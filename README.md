<p align="center">
  <img src="docs/images/dnet-tool-banner-fr.png" alt="DNET Tool — Diagnostic DeviceNet, directement de l’automate" width="1200">
</p>

<h1 align="center">DNET Tool</h1>

<p align="center">
  <strong>Diagnostic DeviceNet pour les automates Allen-Bradley Logix.</strong><br>
  Une vraie application Windows : compteurs de fautes, journal de 20 événements avec heures, pistes de dépannage en français, lus directement dans l’automate.
</p>

<p align="center">
  <a href="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml"><img src="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml/badge.svg?branch=main" alt="État de la CI"></a>
  <a href="https://github.com/Installation-04/DNETTOOL/releases"><img src="https://img.shields.io/github/v/release/Installation-04/DNETTOOL?include_prereleases&amp;label=version&amp;color=0f5d8c" alt="Dernière version, préversions incluses"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-0f5d8c" alt="Licence MIT"></a>
  <img src="https://img.shields.io/badge/Windows-installateur%20%2B%20portable-0f5d8c" alt="Windows: installateur et version portable">
  <img src="https://img.shields.io/badge/EtherNet%2FIP%20%7C%20DF1%20s%C3%A9rie-0f5d8c" alt="EtherNet/IP et DF1 série">
</p>

<p align="center"><a href="README.en.md" lang="en">English</a> · <strong>Français</strong></p>

<p align="center">
  <a href="#installer-dnet-tool"><strong>Installer DNET Tool</strong></a> ·
  <a href="#lapplication">L’application</a> ·
  <a href="#captures-décran">Captures</a> ·
  <a href="docs/STANDARD.md">Guide du standard automate</a> ·
  <a href="https://github.com/Installation-04/DNETTOOL/releases">Téléchargements</a>
</p>

Quand un noeud DeviceNet décroche, l’afficheur du scanner ne montre qu’un numéro. DNET Tool lit le scanner d’un **1769-SDN/B** (CompactLogix, ControlLogix ou module distant) et en fait un portrait clair : quel noeud, quel code d’erreur, depuis quand, combien de fois, et quoi vérifier en premier.

L’outil a deux parties : un petit **standard automate** (un type défini par l’utilisateur, quelques tags et une routine en Structured Text qui journalise les fautes) et une **application Windows** qui lit ces tags par EtherNet/IP ou par câble série. Le standard est généré à partir d’un seul fichier source : la même logique s’installe chez n’importe quel client en quelques minutes. Rien n’est codé en dur pour un site, un slot ou un nom de scanner.

> [!NOTE]
> **Logiciel en bêta.** Les décodeurs, la logique du journal, les exports, l’interface, les mises à jour et les deux protocoles sont couverts par des tests automatisés, mais la lecture des tags de module réels, de la structure `DNET_Log`, la liaison série DF1 et les imports dans Studio 5000 **n’ont pas encore été validés sur un vrai automate**. Essaie-le sur un banc d’essai ou avec l’accord du client avant de t’y fier. Voir les [limites connues](docs/STANDARD.md#7-limites-connues).

## Installer DNET Tool

**Windows (recommandé) : l’installateur**

1. Télécharge `DNET_Tool_Setup_v….exe` depuis les [Releases](https://github.com/Installation-04/DNETTOOL/releases) et vérifie-le avec `SHA256SUMS.txt`.
2. Lance-le. Les programmes ne sont **pas signés** : si SmartScreen affiche un avertissement, choisis *Informations complémentaires → Exécuter quand même*.
3. L’assistant (en français) te laisse choisir d’installer **pour toi seulement** (sans droits administrateur) ou **pour tous les utilisateurs**, ainsi qu’une icône sur le bureau.
4. DNET Tool est installé de façon **permanente** : raccourcis dans le menu Démarrer, entrée dans *Applications et fonctionnalités* (désinstallation propre), dossier `Standard automate` avec les fichiers pour Studio 5000 et la documentation.
5. Au premier lancement, ouvre **Fichier ▸ Nouveau site…**, entre le nom du client, l’adresse de l’automate et les noms des noeuds, puis **Connexion ▸ Connecter** (`F5`). L’application **mémorise chaque site automatiquement** : aucun fichier à modifier ni à copier.

Pour essayer sans automate : raccourci *DNET Tool* avec l’option `--demo`, ou `DNET_Tool.exe --demo`.

**Sans installation :** `DNET_Tool_Portable_v….zip` — décompresse-le n’importe où (clé USB comprise) et lance `DNET_Tool.exe`.

**Support facile.** L’application tient un journal technique (connexion, erreurs, mises à jour, remises à zéro) dans ton dossier de données. **Aide ▸ Copier les infos de support** met dans le presse-papiers la version, Windows, la configuration technique et les dernières lignes du journal, sans nom de client ni notes, prêt à coller dans un courriel ou un billet.

**Mises à jour intégrées.** Le menu **Aide ▸ Rechercher les mises à jour…** lit la dernière version publiée sur GitHub, affiche les nouveautés, télécharge l’installateur, **vérifie sa somme SHA-256**, puis ferme l’application, installe et la relance. Tes sites, réglages et historiques sont conservés. Une vérification discrète se fait aussi au démarrage, une fois par jour (désactivable dans **Options**).

**Désinstaller :** *Applications et fonctionnalités → DNET Tool* (ou le raccourci du menu Démarrer). L’assistant demande s’il faut aussi supprimer tes sites et historiques ; par défaut, ils sont gardés.

**Depuis les sources** (Python 3.11+, avec `tkinter`)

```sh
git clone https://github.com/Installation-04/DNETTOOL.git
cd DNETTOOL/app
pip install -r requirements.txt
python run_dnet_diag.py --demo
```

Pour installer le **standard automate** dans le projet d’un client, utilise le dossier `Standard automate` de l’installation (ou `DNET-Standard-automate.zip` de la release, ou `python plc/make_l5x.py`) et suis le [guide pas à pas](docs/STANDARD.md) (ou le guide PDF `Instructions_installation_automate.pdf` du paquet). La routine existe en **ST ou en ladder** au choix.

<details>
<summary>Options de la ligne de commande</summary>

<br>

```sh
DNET_Tool.exe --demo                                  # données simulées, sans automate
DNET_Tool.exe --connect                               # connexion au démarrage, au dernier site utilisé
DNET_Tool.exe --ip 192.168.1.10                       # remplace l'adresse de l'automate
DNET_Tool.exe --serial COM3 --baud 19200              # DF1 série au lieu d'EtherNet/IP
DNET_Tool.exe --theme sombre                          # thème sombre (clair par défaut)
DNET_Tool.exe --config acme.json                      # avancé : partir d'un fichier de réglages exporté
```

</details>

## L’application

DNET Tool se comporte comme une application Windows classique : barre de menus, barre d’outils, panneau des sites à gauche, onglets, barre d’état, boutons et boîtes de dialogue standard (en français).

| Menu | Ce qu’on y trouve |
| --- | --- |
| **Fichier** | Nouveau site ou dossier, importer / exporter les réglages d’un site, exports CSV (journal, compteurs, statistiques, session, historique, **tout d’un coup dans un dossier**), rapport PDF, sauvegarder tous les sites / restaurer, quitter |
| **Édition** | Copier le résumé, ajouter une note d’intervention, enregistrer une visite, renommer / déplacer / supprimer, rechercher un site, **Réglages du site…** |
| **Affichage** | Panneau des sites, thème sombre, choix de l’onglet (`Ctrl+1` à `Ctrl+9`), vider la session |
| **Connexion** | Connecter / Déconnecter (`F5`), remise à zéro des compteurs, réglages de connexion |
| **Options** | **Mon entreprise (logo et coordonnées des rapports PDF)**, alerte sonore, **clignotement de la barre des tâches**, empêcher la veille du PC, autoriser la remise à zéro, **mises à jour au démarrage**, préversions |
| **Aide** | Guide d’installation du standard, notes de version, signaler un problème, **Rechercher les mises à jour…**, **Copier les infos de support**, dossier des journaux, **À propos** |

## Ce que tu peux faire

| Pour ton appel de service | Dans DNET Tool |
| --- | --- |
| **Voir l’état d’un coup d’œil** | Un bandeau : vert *DeviceNet OK*, rouge *DÉFAUT DEVICENET*, avec l’état du scanner (Run, Idle, Faulted, Disabled) et le nombre de noeuds en défaut. |
| **Trouver le noeud fautif** | Grille des noeuds avec nom, équipement, MAC ID, code d’erreur en français, compteur de fautes et durée de la faute active. Un clic sur un noeud donne la cause probable et les actions recommandées. |
| **Savoir quand c’est arrivé** | Journal des 20 dernières fautes, de la plus récente à la plus ancienne, avec heure d’apparition, heure de disparition et durée, calculées sur l’**horloge de l’automate**. Filtre par noeud. |
| **Obtenir des pistes** | Un onglet **Diagnostic** : beaucoup de noeuds en défaut en même temps pointent vers l’alimentation 24 V, le câble principal ou les terminaisons plutôt que vers autant d’appareils en panne; le code 72 ou 78 distingue une coupure récente d’un noeud qui n’a jamais communiqué; des fautes répétées suggèrent un connecteur intermittent. Ce sont des pistes, pas des conclusions. |
| **Voir tout le réseau** | Une **carte** 8×8 des 64 adresses colorées selon l’état; un clic sur une case donne le détail. |
| **Surveiller toute la nuit** | Laisse le portable branché : le journal de **Session** est gardé par site, un noeud qui **tombe trois fois en une heure** est signalé comme intermittent, et Windows ne se met pas en veille (désactivable). |
| **Organiser clients et sites** | **Dossiers et sous-dossiers**, recherche, déplacer / renommer / supprimer. Chaque site garde ses réglages, les **noms et descriptions des noeuds**, des **notes**, et son historique. Tout est mémorisé automatiquement. |
| **Garder un historique** | Notes d’intervention datées avec **photos et fichiers joints**, et **visites** enregistrées (photo du réseau et des compteurs); l’onglet Statistiques montre l’écart depuis la dernière visite et un **histogramme des fautes** par jour ou par heure. |
| **Sauvegarder et restaurer** | Une copie de tout est faite **automatiquement chaque jour** (14 jours gardés); **Sauvegarder tous les sites…** et **Restaurer…** déplacent tout sur un autre poste, sans rien écraser. |
| **Se fier aux heures** | Si l’horloge de l’automate n’a jamais été réglée (heures comme 1998-01-01), l’outil le dit au lieu d’afficher une faute de 29 ans, et avertit quand elle diffère de celle du portable. |
| **Comprendre le scanner** | Chaque bit de `StatusRegister` expliqué; `DnetPowerDetect` s’affiche tel que lu, avec la mention *à valider*. |
| **Chercher un code** | Dictionnaire des codes d’état DeviceNet 65 à 99 avec cause et action; un code inconnu renvoie au manuel 1769-UM009. |
| **Rédiger le rapport** | CSV du journal, des compteurs, des statistiques, de la session et de l’historique (ou **tout en un seul geste**, ouvrable dans Excel), rapport PDF, et **Copier le résumé** pour ton rapport d’intervention. |
| **Remettre les compteurs à zéro** | Disponible par défaut, toujours confirmé à l’écran. C’est la seule écriture de l’outil (`DNET_ResetCmd`); désactivable par site pour garder l’outil strictement en lecture seule. |
| **Travailler partout** | EtherNet/IP (CompactLogix : IP seule; ControlLogix : IP et slot) ou DF1 série par RS-232 / adaptateur USB-série. La lecture se fait en arrière-plan, avec reconnexion automatique. |

Si le standard n’est pas installé dans l’automate, l’outil le dit clairement et affiche quand même l’état du scanner au lieu de planter. Si le standard installé est plus récent que ce que l’outil supporte, il avertit.

## Captures d’écran

Rendu sous Linux avec le thème « clam », proche de l’aspect Windows (sous Windows, l’application utilise les contrôles natifs).

### Une application Windows classique

![Fenêtre principale: panneau des sites, onglets, grille des noeuds, barre d’état](docs/images/noeuds.png)

![Menu Fichier ouvert](docs/images/menu-fichier.png)

### Mises à jour intégrées

Aide ▸ Rechercher les mises à jour… : nouveautés, téléchargement et installation.

![Boîte « Mises à jour » avec une nouvelle version](docs/images/mises-a-jour.png)

![Menu Aide](docs/images/menu-aide.png)

![Boîte « À propos »](docs/images/a-propos.png)

### Tout le réseau d’un coup d’œil

Les 64 adresses DeviceNet. Ici, une panne de réseau fait tomber les noeuds 12 à 19 en même temps (données simulées).

![Carte du réseau avec les noeuds 12 à 19 en défaut](docs/images/reseau.png)

### Pistes de diagnostic

Quand plusieurs noeuds tombent ensemble, l’outil pointe une cause commune et liste quoi vérifier, dans l’ordre.

![Onglet Diagnostic avec des pistes](docs/images/diagnostic.png)

### Cause probable et quoi faire

Un clic sur un noeud affiche la cause et les actions recommandées, l’historique du noeud, et permet de lui donner un nom et une description.

![Détail d’un noeud](docs/images/detail-noeud.png)

### Journal, session et historique

![Journal des fautes](docs/images/journal.png)

![Session: ce qui change pendant la connexion](docs/images/session.png)

![Historique du site: notes et visites](docs/images/historique.png)

### Réglages du site

Une feuille de propriétés à onglets (Général, Connexion, Noeuds, Options), mémorisée automatiquement pour chaque site.

![Réglages du site, onglet Connexion](docs/images/reglages-connexion.png)

![Réglages du site, onglet Noeuds](docs/images/reglages-noeuds.png)

### Statistiques, scanner, codes et thème sombre

![Statistiques par noeud](docs/images/statistiques.png)

![Onglet Scanner](docs/images/scanner.png)

![Dictionnaire des codes](docs/images/codes.png)

![Thème sombre](docs/images/noeuds-sombre.png)

## Comment ça marche

```
Scanner 1769-SDN/B ──► routine DNET_STATUS ──► tags DNET_Count / DNET_Log / …
                                                     │
                       EtherNet/IP  (pycomm3)  ◄─────┤
                       DF1 série    (RS-232)   ◄─────┘
                                 │
                                 ▼
                       DNET Tool (Windows)  ──►  écran · CSV · PDF · presse-papiers
```

La routine détecte le front montant et descendant du bit de défaut de chaque noeud, compte les fautes et les écrit dans un journal circulaire de 20 événements. L’outil ne fait que lire ces tags et les tags de module du scanner (`Local:1:I.Status…`).

## Choisir le mode de connexion

| Accès | Comment l’utiliser |
| --- | --- |
| **EtherNet/IP** | Par défaut. Entre l’adresse IP de l’automate (barre d’outils ou **Réglages du site…**). Pour un dépannage rapide, un câble Ethernet direct et une IP fixe sur le portable suffisent. |
| **DF1 série** | Pour les automates sans Ethernet. Port RS-232 de la CPU, au besoin avec un adaptateur USB-série (`--serial COM3`). Mêmes tags, cycle plus lent. [Guide série](docs/STANDARD.md#4-branchement-du-portable-à-lautomate). |
| **Port USB de la CPU** | Non supporté : ce n’est pas un port COM, il passe par le driver USB de Rockwell. |
| **Démo** | `--demo` : données simulées avec un noeud en défaut, des événements passés et des compteurs variés. |

## Installer le standard automate

La version du standard est stockée dans `DNET_StdVersion` (actuellement **1**) : l’outil la lit et avertit si elle est absente ou plus récente que celle qu’il supporte. Génère les fichiers d’un client :

```sh
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name PCL_200
```

`--scanner` accepte aussi le nom d’un module distant (par exemple `SDN_Remote`), et les tags peuvent être au scope programme ou contrôleur. Le générateur refuse une routine qui viole les contraintes Logix connues (élément de tableau comme index, index de bit non simple).

La voie sûre est **l’UDT en L5X + le CSV de tags + la routine copiée-collée**. Un programme L5X complet est aussi généré, mais il est **expérimental**. La procédure complète, les contraintes Logix et le tableau de dépannage sont dans le [guide du standard automate](docs/STANDARD.md).

## Documentation et contribution

- **Installer et configurer :** [guide du standard automate](docs/STANDARD.md). Fichiers de réglages facultatifs à importer ou exporter : [exemple EtherNet/IP](config/exemple_client.json), [exemple série](config/exemple_serie.json).
- **Développer et contribuer :** [guide de contribution](CONTRIBUTING.md); lance les tests avec `python -m pytest -q` (sous Linux sans écran : `xvfb-run -a python -m pytest -q`); l’installateur se construit avec `build.bat` (Windows).
- **Suivre le projet :** [journal des changements](CHANGELOG.md), [releases](https://github.com/Installation-04/DNETTOOL/releases), [suivi des issues](https://github.com/Installation-04/DNETTOOL/issues) et [politique de sécurité](SECURITY.md).

Les retours du terrain sont la contribution la plus utile en ce moment : une capture d’écran ou le message exact d’un vrai automate aide plus que tout.

## Licence

DNET Tool est publié sous [licence MIT](LICENSE). C’est une aide au diagnostic : il ne remplace ni la documentation de l’automate ni les procédures de sécurité de l’usine.
